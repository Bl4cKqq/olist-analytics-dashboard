"""Reproducible ETL pipeline for the Olist E-Commerce Analytics Dashboard.

Merges 6 core Olist CSV tables into a single item-level cleaned dataset
(`data/cleaned/olist_cleaned.csv` and `.parquet` if pyarrow is installed).
"""

from pathlib import Path
import numpy as np
import pandas as pd


def get_project_paths() -> tuple[Path, Path]:
    """Locate data/raw and data/cleaned from either project root or notebooks/."""
    base_dir = Path(__file__).resolve().parent
    raw_dir = base_dir / "data" / "raw"

    if not raw_dir.exists():
        cwd = Path(".").resolve()
        for candidate in (cwd, cwd.parent):
            if (candidate / "data" / "raw").exists():
                base_dir = candidate
                raw_dir = base_dir / "data" / "raw"
                break

    if not raw_dir.exists():
        raise FileNotFoundError(
            f"Could not find 'data/raw/' folder. Checked: {raw_dir}"
        )

    clean_dir = base_dir / "data" / "cleaned"
    clean_dir.mkdir(parents=True, exist_ok=True)
    return raw_dir, clean_dir


def main() -> None:
    raw_dir, clean_dir = get_project_paths()
    print(f"Loading raw CSVs from: {raw_dir}\n")

    # 1. Load the 6 core CSV files
    orders = pd.read_csv(raw_dir / "olist_orders_dataset.csv")
    order_items = pd.read_csv(raw_dir / "olist_order_items_dataset.csv")
    products = pd.read_csv(raw_dir / "olist_products_dataset.csv")
    translations = pd.read_csv(
        raw_dir / "product_category_name_translation.csv",
        encoding="utf-8-sig",
    )
    reviews = pd.read_csv(raw_dir / "olist_order_reviews_dataset.csv")
    customers = pd.read_csv(raw_dir / "olist_customers_dataset.csv")

    print("--- Raw Table Shapes ---")
    print(f"orders:       {orders.shape}")
    print(f"order_items:  {order_items.shape}")
    print(f"products:     {products.shape}")
    print(f"translations: {translations.shape}")
    print(f"reviews:      {reviews.shape}")
    print(f"customers:    {customers.shape}\n")

    # 2. Pre-merge prep: parse dates & deduplicate reviews to 1 row per order_id
    date_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in date_cols:
        orders[col] = pd.to_datetime(orders[col], errors="coerce")

    reviews_clean = (
        reviews.groupby("order_id", as_index=False)["review_score"].mean()
    )

    # 3. Safe multi-table merge (grain: 1 row = 1 order item)
    initial_rows = len(order_items)

    df = (
        order_items
        .merge(orders, on="order_id", how="left", validate="m:1")
        .merge(customers, on="customer_id", how="left", validate="m:1")
        .merge(
            products[["product_id", "product_category_name"]],
            on="product_id",
            how="left",
            validate="m:1",
        )
        .merge(translations, on="product_category_name", how="left", validate="m:1")
        .merge(reviews_clean, on="order_id", how="left", validate="m:1")
    )

    assert len(df) == initial_rows, "Row count changed during merge!"
    print(f"Merge verified: {len(df):,} rows (zero duplicate explosion).\n")

    # 4. Data cleaning & standardization
    df["product_category"] = (
        df["product_category_name_english"]
        .fillna(df["product_category_name"])
        .fillna("unknown")
        .str.replace("_", " ", regex=False)
        .str.strip()
        .str.title()
    )
    df["customer_city"] = df["customer_city"].fillna("unknown").str.strip().str.title()
    df["customer_state"] = df["customer_state"].fillna("UNKNOWN").str.strip().str.upper()

    before_filter = len(df)
    df = df[df["order_status"] == "delivered"].copy()
    print(f"Excluded non-delivered items: {before_filter - len(df):,}")

    missing_delivery = df["order_delivered_customer_date"].isna().sum()
    if missing_delivery > 0:
        df = df.dropna(subset=["order_delivered_customer_date"]).copy()
        print(f"Dropped delivered items missing delivery date: {missing_delivery:,}")

    dupes = df.duplicated().sum()
    if dupes > 0:
        df = df.drop_duplicates().copy()
        print(f"Dropped exact duplicate rows: {dupes:,}")

    # 5. Feature engineering
    df["total_item_value"] = df["price"] + df["freight_value"]

    purchase_day = df["order_purchase_timestamp"].dt.normalize()
    delivered_day = df["order_delivered_customer_date"].dt.normalize()
    estimated_day = df["order_estimated_delivery_date"].dt.normalize()

    df["delivery_days"] = (delivered_day - purchase_day).dt.days
    df["estimated_days"] = (estimated_day - purchase_day).dt.days
    df["delay_days"] = (delivered_day - estimated_day).dt.days
    df["is_late"] = df["delay_days"] > 0

    df["purchase_date"] = df["order_purchase_timestamp"].dt.strftime("%Y-%m-%d")
    df["purchase_month"] = df["order_purchase_timestamp"].dt.to_period("M").astype(str)

    neg_delivery = (df["delivery_days"] < 0).sum()
    if neg_delivery > 0:
        df = df[df["delivery_days"] >= 0].copy()
        print(f"Removed impossible negative delivery_days rows: {neg_delivery:,}")

    # 6. Export final columns
    final_columns = [
        "order_id",
        "order_item_id",
        "customer_unique_id",
        "customer_city",
        "customer_state",
        "product_id",
        "product_category",
        "price",
        "freight_value",
        "total_item_value",
        "review_score",
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
        "purchase_date",
        "purchase_month",
        "delivery_days",
        "estimated_days",
        "delay_days",
        "is_late",
    ]
    df_final = df[final_columns].reset_index(drop=True)

    csv_out = clean_dir / "olist_cleaned.csv"
    df_final.to_csv(csv_out, index=False)
    print(f"\nSaved cleaned CSV to: {csv_out}")

    try:
        parquet_out = clean_dir / "olist_cleaned.parquet"
        df_final.to_parquet(parquet_out, index=False)
        print(f"Saved cleaned Parquet to: {parquet_out}")
    except ImportError:
        print("Note: Install 'pyarrow' (`pip install pyarrow`) for .parquet output.")

    # 7. Sanity summary
    orders_view = df_final.drop_duplicates(subset="order_id")
    print("\n================ CLEAN DATASET SUMMARY ================")
    print(f"Final Shape:        {df_final.shape[0]:,} rows x {df_final.shape[1]} columns")
    print(f"Date Range:         {df_final['purchase_date'].min()} to {df_final['purchase_date'].max()}")
    print(f"Unique Orders:      {len(orders_view):,}")
    print(f"Total Gross Sales:  R$ {df_final['total_item_value'].sum():,.2f}")
    print(f"AOV:                R$ {df_final['total_item_value'].sum() / len(orders_view):,.2f}")
    print(f"Late Delivery Rate: {orders_view['is_late'].mean() * 100:.2f}% (order-level)")
    print("Average Review Score (Order-Level, On-Time vs. Late):")
    print(orders_view.groupby("is_late")["review_score"].mean().round(2))


if __name__ == "__main__":
    main()
