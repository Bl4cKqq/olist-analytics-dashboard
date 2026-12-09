"""Export grain-safe, BI-ready CSV tables for Looker Studio and Power BI.

Generates 3 verified tables under `bi/` from `data/cleaned/olist_cleaned.parquet`:
1. `bi/olist_bi_orders.csv` (96,470 rows; 1 row = 1 delivered order) — primary
   Looker Studio data source that prevents multi-item double counting on order-level
   KPIs (late rate, review scores, AOV, delivery timing) while preserving exact
   gross revenue (`R$ 15,418,394.83`).
2. `bi/olist_bi_categories.csv` (74 rows) — exact item-grain Pareto 80/20 table
   matching `sql/02_pareto_categories.sql`.
3. `bi/olist_bi_priority_cities.csv` (10 rows) — exact Top 10 priority cities
   action table matching `sql/03_priority_bottlenecks.sql`.
"""

from pathlib import Path
import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
CLEAN_DIR = BASE_DIR / "data" / "cleaned"
BI_DIR = BASE_DIR / "bi"

PLAYBOOK_MAP = {
    "Rio De Janeiro, RJ": "Greater Rio Corridor",
    "Niteroi, RJ": "Greater Rio Corridor",
    "Sao Goncalo, RJ": "Greater Rio Corridor",
    "Salvador, BA": "Long-Haul Northeast",
    "Fortaleza, CE": "Long-Haul Northeast",
    "Sao Paulo, SP": "High-Volume Core",
    "Belo Horizonte, MG": "High-Volume Core",
    "Porto Alegre, RS": "High-Volume Core",
    "Brasilia, DF": "High-Volume Core",
    "Campinas, SP": "High-Volume Core",
}


def load_cleaned() -> pd.DataFrame:
    parquet_path = CLEAN_DIR / "olist_cleaned.parquet"
    csv_path = CLEAN_DIR / "olist_cleaned.csv"
    if parquet_path.exists():
        return pd.read_parquet(parquet_path)
    if csv_path.exists():
        return pd.read_csv(csv_path)
    raise FileNotFoundError("Cleaned dataset not found. Run `py clean_data.py` first.")


def build_orders_bi_table(df: pd.DataFrame) -> pd.DataFrame:
    """Roll item-level rows up to exact 1-row-per-order grain for BI tools."""
    # Financial rollup per order
    order_financials = (
        df.groupby("order_id", as_index=False)
        .agg(
            order_revenue=("total_item_value", "sum"),
            order_price=("price", "sum"),
            order_freight=("freight_value", "sum"),
            item_count=("order_item_id", "count"),
        )
    )

    # Primary category per order (highest spend category within that order)
    primary_cat = (
        df.groupby(["order_id", "product_category"], as_index=False)["total_item_value"]
        .sum()
        .sort_values(
            ["order_id", "total_item_value", "product_category"],
            ascending=[True, False, True],
        )
        .drop_duplicates(subset="order_id")[["order_id", "product_category"]]
        .rename(columns={"product_category": "primary_category"})
    )

    # Order-level logistics & review attributes (1 row per order)
    order_attrs = df.drop_duplicates(subset="order_id")[
        [
            "order_id",
            "purchase_date",
            "purchase_month",
            "customer_city",
            "customer_state",
            "delivery_days",
            "estimated_days",
            "delay_days",
            "is_late",
            "review_score",
        ]
    ].copy()

    orders_bi = (
        order_attrs.merge(order_financials, on="order_id", how="inner", validate="1:1")
        .merge(primary_cat, on="order_id", how="inner", validate="1:1")
    )
    assert len(orders_bi) == df["order_id"].nunique(), "Order grain mismatch!"

    orders_bi["city_state"] = (
        orders_bi["customer_city"] + ", " + orders_bi["customer_state"]
    )
    orders_bi["is_late"] = orders_bi["is_late"].astype(int)
    orders_bi["is_reviewed"] = orders_bi["review_score"].notna().astype(int)
    orders_bi["is_late_reviewed"] = (
        (orders_bi["is_late"] == 1) & (orders_bi["is_reviewed"] == 1)
    ).astype(int)
    orders_bi["is_bad_review"] = np.where(
        orders_bi["review_score"].notna(),
        (orders_bi["review_score"] <= 3).astype(float),
        np.nan,
    )
    orders_bi["is_1star_review"] = np.where(
        orders_bi["review_score"].notna(),
        (orders_bi["review_score"] == 1).astype(float),
        np.nan,
    )

    bins = [-np.inf, -1, 0, 3, 7, np.inf]
    bucket_labels = [
        "Early",
        "On Time",
        "1-3 Days Late",
        "4-7 Days Late",
        "8+ Days Late",
    ]
    orders_bi["delay_bucket"] = pd.cut(
        orders_bi["delay_days"], bins=bins, labels=bucket_labels
    ).astype(str)
    sort_map = {label: idx + 1 for idx, label in enumerate(bucket_labels)}
    orders_bi["delay_bucket_sort"] = orders_bi["delay_bucket"].map(sort_map)

    ordered_cols = [
        "order_id",
        "purchase_date",
        "purchase_month",
        "customer_state",
        "customer_city",
        "city_state",
        "primary_category",
        "item_count",
        "order_price",
        "order_freight",
        "order_revenue",
        "delivery_days",
        "estimated_days",
        "delay_days",
        "delay_bucket",
        "delay_bucket_sort",
        "is_late",
        "is_reviewed",
        "is_late_reviewed",
        "review_score",
        "is_bad_review",
        "is_1star_review",
    ]
    return orders_bi[ordered_cols].sort_values(
        ["purchase_date", "order_id"]
    ).reset_index(drop=True)


def build_categories_bi_table(df: pd.DataFrame) -> pd.DataFrame:
    """Exact item-grain Pareto 80/20 category summary matching SQL."""
    cats = (
        df.groupby("product_category", as_index=False)
        .agg(
            gross_revenue=("total_item_value", "sum"),
            items_sold=("order_item_id", "count"),
            avg_review_score=("review_score", "mean"),
        )
        .sort_values(["gross_revenue", "product_category"], ascending=[False, True])
        .reset_index(drop=True)
    )
    total_rev = cats["gross_revenue"].sum()
    cats["revenue_rank"] = np.arange(1, len(cats) + 1)
    cats["revenue_share_pct"] = (cats["gross_revenue"] / total_rev * 100.0).round(4)
    cats["cumulative_revenue_share_pct"] = (
        cats["gross_revenue"].cumsum() / total_rev * 100.0
    ).round(4)
    prev_cum = cats["cumulative_revenue_share_pct"].shift(1, fill_value=0.0)
    cats["in_pareto_80"] = (prev_cum < 80.0).astype(int)
    cats["pareto_group"] = np.where(
        cats["in_pareto_80"] == 1, "Top 80% Drivers (18)", "Long Tail (56)"
    )
    cats["gross_revenue"] = cats["gross_revenue"].round(2)
    cats["avg_review_score"] = cats["avg_review_score"].round(4)
    return cats[
        [
            "revenue_rank",
            "product_category",
            "gross_revenue",
            "items_sold",
            "avg_review_score",
            "revenue_share_pct",
            "cumulative_revenue_share_pct",
            "in_pareto_80",
            "pareto_group",
        ]
    ]


def build_priority_cities_bi_table(orders_bi: pd.DataFrame) -> pd.DataFrame:
    """Exact Top 10 priority cities table matching SQL and README."""
    rev = orders_bi[orders_bi["is_reviewed"] == 1].copy()
    total_rev_orders = len(rev)
    total_late_rev = int(rev["is_late"].sum())
    on_time_avg = float(rev.loc[rev["is_late"] == 0, "review_score"].mean())

    rev["late_review_score"] = rev["review_score"].where(rev["is_late"] == 1)
    cities = (
        rev.groupby(["city_state", "customer_state"], as_index=False)
        .agg(
            reviewed_orders=("order_id", "count"),
            late_orders=("is_late", "sum"),
            median_delivery_days=("delivery_days", "median"),
            avg_rating=("review_score", "mean"),
            avg_rating_when_late=("late_review_score", "mean"),
        )
    )
    cities = cities[cities["reviewed_orders"] >= 300].copy()
    cities["late_rate_pct"] = (
        cities["late_orders"] / cities["reviewed_orders"] * 100.0
    ).round(2)
    cities["share_of_all_delays_pct"] = (
        cities["late_orders"] / total_late_rev * 100.0
    ).round(2)
    cities["platform_rating_lift"] = (
        cities["late_orders"]
        * (on_time_avg - cities["avg_rating_when_late"].fillna(on_time_avg))
        / total_rev_orders
    ).round(4)
    cities["avg_rating"] = cities["avg_rating"].round(2)
    cities["avg_rating_when_late"] = cities["avg_rating_when_late"].round(2)

    top10 = (
        cities.sort_values(
            ["late_orders", "reviewed_orders", "city_state"],
            ascending=[False, False, True],
        )
        .head(10)
        .reset_index(drop=True)
    )
    top10["priority_rank"] = np.arange(1, len(top10) + 1)
    top10["region_playbook"] = top10["city_state"].map(PLAYBOOK_MAP).fillna("Other")

    return top10[
        [
            "priority_rank",
            "city_state",
            "customer_state",
            "region_playbook",
            "reviewed_orders",
            "late_orders",
            "late_rate_pct",
            "median_delivery_days",
            "avg_rating",
            "avg_rating_when_late",
            "share_of_all_delays_pct",
            "platform_rating_lift",
        ]
    ]


def verify_exports(
    orders_bi: pd.DataFrame,
    cats_bi: pd.DataFrame,
    cities_bi: pd.DataFrame,
) -> None:
    """Assert 100% reconciliation against locked project metrics."""
    gross_rev = orders_bi["order_revenue"].sum()
    unique_orders = len(orders_bi)
    aov = gross_rev / unique_orders
    late_rate = orders_bi["is_late"].mean() * 100.0
    rev_late_rate = (
        orders_bi["is_late_reviewed"].sum() / orders_bi["is_reviewed"].sum() * 100.0
    )
    avg_review = orders_bi["review_score"].mean()
    on_time_rev = orders_bi.loc[orders_bi["is_late"] == 0, "review_score"].mean()
    late_rev = orders_bi.loc[orders_bi["is_late"] == 1, "review_score"].mean()
    severe_rev = orders_bi.loc[
        orders_bi["delay_bucket"] == "8+ Days Late", "review_score"
    ].mean()

    assert unique_orders == 96_470, f"Expected 96,470 orders, got {unique_orders}"
    assert int(orders_bi["is_reviewed"].sum()) == 95_824
    assert abs(gross_rev - 15_418_394.83) <= 0.01, f"Revenue mismatch: {gross_rev}"
    assert abs(cats_bi["gross_revenue"].sum() - 15_418_394.83) <= 0.05
    assert abs(aov - 159.83) <= 0.01
    assert abs(late_rate - 6.77) <= 0.01
    assert abs(rev_late_rate - 6.66) <= 0.01
    assert abs(avg_review - 4.16) <= 0.01
    assert abs(on_time_rev - 4.29) <= 0.01
    assert abs(late_rev - 2.27) <= 0.01
    assert abs(severe_rev - 1.70) <= 0.01
    assert int(cats_bi["in_pareto_80"].sum()) == 18
    assert len(cities_bi) == 10
    assert abs(cities_bi["share_of_all_delays_pct"].sum() - 36.45) <= 0.05
    assert abs(cities_bi["platform_rating_lift"].sum() - 0.0516) <= 0.001

    print("================ BI EXPORT RECONCILIATION PASS ================")
    print(f"Orders BI rows:      {len(orders_bi):,} (1 row = 1 order)")
    print(f"Gross Revenue:       R$ {gross_rev:,.2f}")
    print(f"AOV:                 R$ {aov:,.2f}")
    print(f"Late Rate (All):     {late_rate:.2f}% | Reviewed: {rev_late_rate:.2f}%")
    print(f"Avg Review Score:    {avg_review:.2f} (On-Time {on_time_rev:.2f} vs Late {late_rev:.2f})")
    print(f"Categories BI rows:  {len(cats_bi)} (Pareto 80%: {int(cats_bi['in_pareto_80'].sum())})")
    print(f"Priority Cities:     {len(cities_bi)} ({cities_bi['share_of_all_delays_pct'].sum():.2f}% of delays)")


def main() -> None:
    BI_DIR.mkdir(parents=True, exist_ok=True)
    df = load_cleaned()

    orders_bi = build_orders_bi_table(df)
    cats_bi = build_categories_bi_table(df)
    cities_bi = build_priority_cities_bi_table(orders_bi)

    verify_exports(orders_bi, cats_bi, cities_bi)

    orders_path = BI_DIR / "olist_bi_orders.csv"
    cats_path = BI_DIR / "olist_bi_categories.csv"
    cities_path = BI_DIR / "olist_bi_priority_cities.csv"
    cube_path = BI_DIR / "olist_bi_sheets_cube.csv"
    xlsx_path = BI_DIR / "olist_looker_studio.xlsx"

    # Build lightweight additive OLAP cube (96,470 -> 15,854 rows) for fast Google Sheets + Looker Studio
    cube_src = orders_bi.copy()
    cube_src["month_start"] = cube_src["purchase_month"] + "-01"
    cube = cube_src.groupby(
        [
            "month_start",
            "purchase_month",
            "customer_state",
            "primary_category",
            "delay_bucket",
            "delay_bucket_sort",
        ],
        as_index=False,
    ).agg(
        order_count=("order_id", "count"),
        order_revenue=("order_revenue", "sum"),
        late_order_count=("is_late", "sum"),
        reviewed_order_count=("is_reviewed", "sum"),
        review_score_sum=("review_score", "sum"),
    )
    cube["order_revenue"] = cube["order_revenue"].round(2)
    cube["review_score_sum"] = cube["review_score_sum"].round(4)

    assert cube["order_count"].sum() == 96_470
    assert abs(cube["order_revenue"].sum() - 15_418_394.83) <= 0.05

    orders_bi.to_csv(orders_path, index=False)
    cats_bi.to_csv(cats_path, index=False)
    cities_bi.to_csv(cities_path, index=False)
    cube.to_csv(cube_path, index=False)

    exported = [orders_path, cats_path, cities_path, cube_path]
    try:
        import openpyxl  # noqa: F401

        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            cube.to_excel(writer, sheet_name="orders_cube", index=False)
            cats_bi.to_excel(writer, sheet_name="categories", index=False)
            cities_bi.to_excel(writer, sheet_name="priority_cities", index=False)
        exported.append(xlsx_path)
    except ImportError:
        pass

    print("\nExported:")
    for p in exported:
        print(f"- {p.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
