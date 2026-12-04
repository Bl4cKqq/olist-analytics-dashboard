"""Build local SQLite star schema, run SQL analytics queries, and reconcile vs. Pandas.

Usage:
    py run_sql_checks.py
    # or: python run_sql_checks.py

Works on any fresh clone using `data/cleaned/olist_cleaned.parquet` (or `.csv`),
with zero external database dependencies beyond Python's built-in `sqlite3`.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CLEAN_DIR = DATA_DIR / "cleaned"
RAW_DIR = DATA_DIR / "raw"
SQL_DIR = BASE_DIR / "sql"
DB_PATH = DATA_DIR / "analytics.db"


def load_cleaned_dataset() -> pd.DataFrame:
    """Load the cleaned Olist item-level dataset (Parquet preferred, CSV fallback)."""
    parquet_path = CLEAN_DIR / "olist_cleaned.parquet"
    csv_path = CLEAN_DIR / "olist_cleaned.csv"

    if parquet_path.exists():
        df = pd.read_parquet(parquet_path)
        source = parquet_path.name
    elif csv_path.exists():
        df = pd.read_csv(
            csv_path,
            parse_dates=[
                "order_purchase_timestamp",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
        )
        source = csv_path.name
    else:
        raise FileNotFoundError(
            f"Cleaned dataset not found in {CLEAN_DIR}. Run `py clean_data.py` first."
        )

    for col in (
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ):
        df[col] = pd.to_datetime(df[col], errors="coerce")

    df["is_late"] = df["is_late"].astype(bool)
    print(f"Loaded cleaned dataset ({source}): {len(df):,} rows x {df.shape[1]} columns")
    return df


def assert_close(
    label: str,
    sql_val: float,
    pd_val: float,
    tol: float = 0.01,
) -> None:
    """Assert two numeric values agree within absolute tolerance."""
    if pd.isna(sql_val) and pd.isna(pd_val):
        return
    if pd.isna(sql_val) or pd.isna(pd_val):
        raise AssertionError(
            f"Mismatch on '{label}': SQL={sql_val!r} vs Pandas={pd_val!r}"
        )
    diff = abs(float(sql_val) - float(pd_val))
    if diff > tol:
        raise AssertionError(
            f"Mismatch on '{label}': SQL={sql_val:.6f} vs Pandas={pd_val:.6f} "
            f"(diff={diff:.6f} > tol={tol})"
        )


def build_sqlite_star_schema(df: pd.DataFrame, db_path: Path) -> sqlite3.Connection:
    """Materialize normalized star-schema tables into local SQLite and verify integrity."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA temp_store = MEMORY;")

    # --- 1. Normalize DataFrames cleanly before loading ---
    # Products dimension (1:1 verified: product_id -> product_category)
    products_df = (
        df[["product_id", "product_category"]]
        .drop_duplicates()
        .sort_values("product_id")
        .reset_index(drop=True)
    )
    assert products_df["product_id"].is_unique, (
        "products dimension violates 1:1 product_id -> product_category mapping!"
    )

    # Customers dimension (surrogate key per distinct customer_unique_id + city + state
    # so customers who ordered from multiple cities retain exact per-order city/state)
    customers_df = (
        df[["customer_unique_id", "customer_city", "customer_state"]]
        .drop_duplicates()
        .sort_values(["customer_unique_id", "customer_city", "customer_state"])
        .reset_index(drop=True)
    )
    customers_df.insert(0, "customer_key", np.arange(1, len(customers_df) + 1, dtype=int))

    # Orders fact/header table (1 row = 1 unique delivered order)
    order_cols = [
        "order_id",
        "customer_unique_id",
        "customer_city",
        "customer_state",
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
        "purchase_date",
        "purchase_month",
        "delivery_days",
        "estimated_days",
        "delay_days",
        "is_late",
        "review_score",
    ]
    orders_raw = df[order_cols].drop_duplicates().reset_index(drop=True)
    assert orders_raw["order_id"].is_unique, (
        "orders table violates 1:1 order_id uniqueness!"
    )
    assert len(orders_raw) == df["order_id"].nunique(), (
        "orders row count does not match unique order_id count!"
    )

    orders_df = orders_raw.merge(
        customers_df,
        on=["customer_unique_id", "customer_city", "customer_state"],
        how="left",
        validate="m:1",
    )
    assert orders_df["customer_key"].notna().all(), "Unmatched customer_key in orders!"
    assert len(orders_df) == len(orders_raw), "orders row count changed on customer join!"

    # Order items fact table (1 row = 1 delivered order item)
    order_items_df = df[
        [
            "order_id",
            "order_item_id",
            "product_id",
            "price",
            "freight_value",
            "total_item_value",
        ]
    ].copy()
    assert not order_items_df.duplicated(subset=["order_id", "order_item_id"]).any(), (
        "order_items violates composite PK (order_id, order_item_id)!"
    )

    # --- 2. Create normalized schema with PKs, FKs, and indexes ---
    conn.executescript(
        """
        CREATE TABLE customers (
            customer_key        INTEGER PRIMARY KEY,
            customer_unique_id  TEXT    NOT NULL,
            customer_city       TEXT    NOT NULL,
            customer_state      TEXT    NOT NULL,
            UNIQUE (customer_unique_id, customer_city, customer_state)
        );

        CREATE TABLE products (
            product_id        TEXT PRIMARY KEY,
            product_category  TEXT NOT NULL
        );

        CREATE TABLE orders (
            order_id                       TEXT    PRIMARY KEY,
            customer_key                   INTEGER NOT NULL,
            order_purchase_timestamp       TEXT    NOT NULL,
            order_delivered_customer_date  TEXT    NOT NULL,
            order_estimated_delivery_date  TEXT    NOT NULL,
            purchase_date                  TEXT    NOT NULL,
            purchase_month                 TEXT    NOT NULL,
            delivery_days                  INTEGER NOT NULL,
            estimated_days                 INTEGER NOT NULL,
            delay_days                     INTEGER NOT NULL,
            is_late                        INTEGER NOT NULL CHECK (is_late IN (0, 1)),
            review_score                   REAL,
            FOREIGN KEY (customer_key) REFERENCES customers (customer_key)
        );

        CREATE TABLE order_items (
            order_id          TEXT    NOT NULL,
            order_item_id     INTEGER NOT NULL,
            product_id        TEXT    NOT NULL,
            price             REAL    NOT NULL,
            freight_value     REAL    NOT NULL,
            total_item_value  REAL    NOT NULL,
            PRIMARY KEY (order_id, order_item_id),
            FOREIGN KEY (order_id)   REFERENCES orders (order_id),
            FOREIGN KEY (product_id) REFERENCES products (product_id)
        );
        """
    )

    # --- 3. Bulk-load normalized tables ---
    with conn:
        conn.executemany(
            """
            INSERT INTO customers (
                customer_key, customer_unique_id, customer_city, customer_state
            ) VALUES (?, ?, ?, ?)
            """,
            customers_df.itertuples(index=False, name=None),
        )

        conn.executemany(
            "INSERT INTO products (product_id, product_category) VALUES (?, ?)",
            products_df.itertuples(index=False, name=None),
        )

        orders_insert = pd.DataFrame(
            {
                "order_id": orders_df["order_id"],
                "customer_key": orders_df["customer_key"].astype(int),
                "order_purchase_timestamp": orders_df[
                    "order_purchase_timestamp"
                ].dt.strftime("%Y-%m-%d %H:%M:%S"),
                "order_delivered_customer_date": orders_df[
                    "order_delivered_customer_date"
                ].dt.strftime("%Y-%m-%d %H:%M:%S"),
                "order_estimated_delivery_date": orders_df[
                    "order_estimated_delivery_date"
                ].dt.strftime("%Y-%m-%d %H:%M:%S"),
                "purchase_date": orders_df["purchase_date"],
                "purchase_month": orders_df["purchase_month"],
                "delivery_days": orders_df["delivery_days"].astype(int),
                "estimated_days": orders_df["estimated_days"].astype(int),
                "delay_days": orders_df["delay_days"].astype(int),
                "is_late": orders_df["is_late"].astype(int),
                "review_score": orders_df["review_score"]
                .astype(object)
                .where(orders_df["review_score"].notna(), None),
            }
        )
        conn.executemany(
            """
            INSERT INTO orders (
                order_id, customer_key, order_purchase_timestamp,
                order_delivered_customer_date, order_estimated_delivery_date,
                purchase_date, purchase_month, delivery_days, estimated_days,
                delay_days, is_late, review_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            orders_insert.itertuples(index=False, name=None),
        )

        conn.executemany(
            """
            INSERT INTO order_items (
                order_id, order_item_id, product_id, price, freight_value, total_item_value
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            order_items_df.itertuples(index=False, name=None),
        )

        conn.executescript(
            """
            CREATE INDEX idx_orders_customer_key   ON orders (customer_key);
            CREATE INDEX idx_orders_purchase_date  ON orders (purchase_date);
            CREATE INDEX idx_orders_purchase_month ON orders (purchase_month);
            CREATE INDEX idx_orders_is_late        ON orders (is_late);
            CREATE INDEX idx_order_items_order_id  ON order_items (order_id);
            CREATE INDEX idx_order_items_product   ON order_items (product_id);
            CREATE INDEX idx_products_category     ON products (product_category);
            CREATE INDEX idx_customers_city_state  ON customers (customer_city, customer_state);
            ANALYZE;
            """
        )

    # --- 4. Verify schema integrity & 1:1 / m:1 join invariants ---
    fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
    assert not fk_violations, f"SQLite foreign key violations: {fk_violations[:5]}"

    counts = {
        tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0]
        for tbl in ("customers", "products", "orders", "order_items")
    }
    assert counts["customers"] == len(customers_df)
    assert counts["products"] == len(products_df)
    assert counts["orders"] == len(orders_df)
    assert counts["order_items"] == len(order_items_df)

    null_reviews_sql = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE review_score IS NULL;"
    ).fetchone()[0]
    null_reviews_pd = int(orders_df["review_score"].isna().sum())
    assert null_reviews_sql == null_reviews_pd, (
        f"NULL review_score mismatch: SQL={null_reviews_sql} vs Pandas={null_reviews_pd}"
    )

    order_join_count = conn.execute(
        "SELECT COUNT(*) FROM orders o INNER JOIN customers c ON o.customer_key = c.customer_key;"
    ).fetchone()[0]
    assert order_join_count == counts["orders"], "orders <-> customers m:1 join mismatch!"

    full_star_count = conn.execute(
        """
        SELECT COUNT(*)
        FROM order_items oi
        INNER JOIN orders o ON oi.order_id = o.order_id
        INNER JOIN products p ON oi.product_id = p.product_id
        INNER JOIN customers c ON o.customer_key = c.customer_key;
        """
    ).fetchone()[0]
    assert full_star_count == counts["order_items"], "Full star-schema join count mismatch!"

    print(
        f"Built SQLite star schema at: {db_path.relative_to(BASE_DIR)} "
        f"(SQLite {sqlite3.sqlite_version})"
    )
    print(
        f"  Table row counts -> order_items: {counts['order_items']:,} | "
        f"orders: {counts['orders']:,} | products: {counts['products']:,} | "
        f"customers: {counts['customers']:,}"
    )
    print(
        f"  Integrity checks -> FK violations: 0 | NULL order reviews: {null_reviews_sql:,} | "
        f"Full star join: {full_star_count:,} rows (exact 1:1 / m:1 match)"
    )
    return conn


def run_sql_file(conn: sqlite3.Connection, sql_file: Path) -> pd.DataFrame:
    """Execute a .sql file against SQLite and return the result as a DataFrame."""
    query = sql_file.read_text(encoding="utf-8")
    return pd.read_sql_query(query, conn)


def reconcile_kpis(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    """Run 01_kpi_summary.sql and assert exact reconciliation with Pandas."""
    sql_df = run_sql_file(conn, SQL_DIR / "01_kpi_summary.sql")
    assert len(sql_df) == 1, f"Expected 1 KPI summary row, got {len(sql_df)}"
    sql_row = sql_df.iloc[0]

    orders_df = df.drop_duplicates(subset="order_id")
    reviewed = orders_df.dropna(subset=["review_score"])

    pd_kpis = {
        "total_items": len(df),
        "unique_orders": len(orders_df),
        "reviewed_orders": len(reviewed),
        "active_categories": int(df["product_category"].nunique()),
        "gross_revenue_brl": float(df["total_item_value"].sum()),
        "avg_order_value_brl": float(df["total_item_value"].sum() / len(orders_df)),
        "late_orders_all": int(orders_df["is_late"].sum()),
        "late_rate_all_pct": float(orders_df["is_late"].mean() * 100.0),
        "late_orders_reviewed": int(reviewed["is_late"].sum()),
        "late_rate_reviewed_pct": float(reviewed["is_late"].mean() * 100.0),
        "avg_review_overall": float(reviewed["review_score"].mean()),
        "avg_review_on_time": float(reviewed.loc[~reviewed["is_late"], "review_score"].mean()),
        "avg_review_late": float(reviewed.loc[reviewed["is_late"], "review_score"].mean()),
        "rating_drop_late_vs_on_time": float(
            reviewed.loc[~reviewed["is_late"], "review_score"].mean()
            - reviewed.loc[reviewed["is_late"], "review_score"].mean()
        ),
        "severe_late_reviewed_orders_8plus": int((reviewed["delay_days"] >= 8).sum()),
        "avg_review_8plus_days_late": float(
            reviewed.loc[reviewed["delay_days"] >= 8, "review_score"].mean()
        ),
    }

    exact_int_cols = {
        "total_items",
        "unique_orders",
        "reviewed_orders",
        "active_categories",
        "late_orders_all",
        "late_orders_reviewed",
        "severe_late_reviewed_orders_8plus",
    }
    for key, pd_val in pd_kpis.items():
        if key in exact_int_cols:
            assert int(sql_row[key]) == int(pd_val), (
                f"Integer KPI mismatch on '{key}': SQL={sql_row[key]} vs Pandas={pd_val}"
            )
        else:
            tol = 0.01 if key.endswith("_brl") else 0.001
            assert_close(f"KPI.{key}", float(sql_row[key]), float(pd_val), tol=tol)

    print("\n[1/4] 01_kpi_summary.sql — PASS (SQL vs. Pandas reconciled)")
    print(
        f"  Gross Revenue:       R$ {sql_row['gross_revenue_brl']:,.2f}  "
        f"(Pandas: R$ {pd_kpis['gross_revenue_brl']:,.2f})"
    )
    print(
        f"  Unique Orders:       {int(sql_row['unique_orders']):,}  "
        f"(Items: {int(sql_row['total_items']):,} | Reviewed: {int(sql_row['reviewed_orders']):,})"
    )
    print(
        f"  AOV:                 R$ {sql_row['avg_order_value_brl']:,.2f}  "
        f"(Pandas: R$ {pd_kpis['avg_order_value_brl']:,.2f})"
    )
    print(
        f"  Late Rate (All):     {sql_row['late_rate_all_pct']:.2f}%  "
        f"({int(sql_row['late_orders_all']):,} / {int(sql_row['unique_orders']):,})"
    )
    print(
        f"  Late Rate (Reviewed):{sql_row['late_rate_reviewed_pct']:6.2f}%  "
        f"({int(sql_row['late_orders_reviewed']):,} / {int(sql_row['reviewed_orders']):,})"
    )
    print(
        f"  Avg Review Score:    {sql_row['avg_review_overall']:.2f} overall | "
        f"{sql_row['avg_review_on_time']:.2f} on-time | "
        f"{sql_row['avg_review_late']:.2f} late (-{sql_row['rating_drop_late_vs_on_time']:.2f}) | "
        f"{sql_row['avg_review_8plus_days_late']:.2f} when 8+ days late "
        f"(n={int(sql_row['severe_late_reviewed_orders_8plus']):,})"
    )


def reconcile_pareto(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    """Run 02_pareto_categories.sql and assert exact reconciliation with Pandas."""
    sql_df = run_sql_file(conn, SQL_DIR / "02_pareto_categories.sql")

    pd_df = (
        df.groupby("product_category", as_index=False)
        .agg(
            items_sold=("order_item_id", "count"),
            unique_orders=("order_id", "nunique"),
            gross_revenue_brl=("total_item_value", "sum"),
            avg_review_score=("review_score", "mean"),
        )
        .sort_values(["gross_revenue_brl", "product_category"], ascending=[False, True])
        .reset_index(drop=True)
    )
    total_rev = pd_df["gross_revenue_brl"].sum()
    pd_df["revenue_share_pct"] = pd_df["gross_revenue_brl"] / total_rev * 100.0
    pd_df["cumulative_share_pct"] = (
        pd_df["gross_revenue_brl"].cumsum() / total_rev * 100.0
    )
    top_80_count_pd = min(int((pd_df["cumulative_share_pct"] <= 80.0).sum()) + 1, len(pd_df))
    pd_df["in_pareto_80"] = (np.arange(len(pd_df)) < top_80_count_pd).astype(int)

    assert len(sql_df) == len(pd_df) == 74, (
        f"Expected 74 categories, SQL={len(sql_df)}, Pandas={len(pd_df)}"
    )
    top_80_count_sql = int(sql_df["in_pareto_80"].sum())
    assert top_80_count_sql == top_80_count_pd == 18, (
        f"Pareto 80/20 count mismatch: SQL={top_80_count_sql} vs Pandas={top_80_count_pd}"
    )
    assert sql_df["product_category"].tolist() == pd_df["product_category"].tolist(), (
        "Category ranking order mismatch between SQL and Pandas!"
    )
    assert sql_df["items_sold"].tolist() == pd_df["items_sold"].tolist(), (
        "Category items_sold mismatch!"
    )
    assert sql_df["unique_orders"].tolist() == pd_df["unique_orders"].tolist(), (
        "Category unique_orders mismatch!"
    )
    assert sql_df["in_pareto_80"].tolist() == pd_df["in_pareto_80"].tolist(), (
        "Category in_pareto_80 flags mismatch!"
    )

    for idx in range(len(pd_df)):
        cat = pd_df.loc[idx, "product_category"]
        assert_close(
            f"Pareto[{cat}].gross_revenue_brl",
            sql_df.loc[idx, "gross_revenue_brl"],
            pd_df.loc[idx, "gross_revenue_brl"],
            tol=0.01,
        )
        assert_close(
            f"Pareto[{cat}].avg_review_score",
            sql_df.loc[idx, "avg_review_score"],
            pd_df.loc[idx, "avg_review_score"],
            tol=0.001,
        )
        assert_close(
            f"Pareto[{cat}].revenue_share_pct",
            sql_df.loc[idx, "revenue_share_pct"],
            pd_df.loc[idx, "revenue_share_pct"],
            tol=0.001,
        )
        assert_close(
            f"Pareto[{cat}].cumulative_share_pct",
            sql_df.loc[idx, "cumulative_share_pct"],
            pd_df.loc[idx, "cumulative_share_pct"],
            tol=0.001,
        )

    assert_close(
        "Pareto.total_revenue_brl",
        sql_df["gross_revenue_brl"].sum(),
        total_rev,
        tol=0.05,
    )

    print("\n[2/4] 02_pareto_categories.sql — PASS (SQL vs. Pandas reconciled)")
    print(
        f"  Pareto 80/20: {top_80_count_sql} of {len(sql_df)} categories "
        f"({top_80_count_sql / len(sql_df) * 100:.1f}%) drive "
        f"{sql_df.loc[top_80_count_sql - 1, 'cumulative_share_pct']:.2f}% of gross revenue."
    )
    print("  Top 10 Categories:")
    top10 = sql_df.head(10)
    for rank, cat, rev, share, cum, rating in zip(
        top10["revenue_rank"],
        top10["product_category"],
        top10["gross_revenue_brl"],
        top10["revenue_share_pct"],
        top10["cumulative_share_pct"],
        top10["avg_review_score"],
    ):
        print(
            f"    {int(rank):>2}. {cat:<25} R$ {rev:>12,.2f}  "
            f"({share:>5.2f}% | cum {cum:>5.2f}% | avg {rating:.2f})"
        )


def reconcile_priority_cities(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    """Run 03_priority_bottlenecks.sql and assert exact reconciliation with Pandas."""
    sql_df = run_sql_file(conn, SQL_DIR / "03_priority_bottlenecks.sql")

    orders_df = df.drop_duplicates(subset="order_id")
    reviewed = orders_df.dropna(subset=["review_score"]).copy()
    reviewed["city_state"] = reviewed["customer_city"] + ", " + reviewed["customer_state"]

    total_rev_orders = len(reviewed)
    total_late = int(reviewed["is_late"].sum())
    on_time_avg = float(reviewed.loc[~reviewed["is_late"], "review_score"].mean())

    late_reviews = (
        reviewed.loc[reviewed["is_late"]]
        .groupby("city_state", as_index=False)["review_score"]
        .mean()
        .rename(columns={"review_score": "avg_rating_when_late"})
    )
    city_stats = (
        reviewed.groupby("city_state", as_index=False)
        .agg(
            total_orders=("order_id", "count"),
            late_orders=("is_late", "sum"),
            late_rate_pct=("is_late", lambda x: x.mean() * 100.0),
            median_delivery_days=("delivery_days", "median"),
            avg_rating=("review_score", "mean"),
        )
        .merge(late_reviews, on="city_state", how="left", validate="1:1")
    )

    big_cities = city_stats[city_stats["total_orders"] >= 300].copy()
    big_cities["share_of_all_delays_pct"] = big_cities["late_orders"] / total_late * 100.0
    big_cities["platform_rating_lift"] = (
        big_cities["late_orders"]
        * (on_time_avg - big_cities["avg_rating_when_late"].fillna(on_time_avg))
        / total_rev_orders
    )
    pd_top10 = (
        big_cities.sort_values(
            ["late_orders", "total_orders", "city_state"],
            ascending=[False, False, True],
        )
        .head(10)
        .reset_index(drop=True)
    )

    assert len(sql_df) == len(pd_top10) == 10, (
        f"Expected 10 priority cities, SQL={len(sql_df)}, Pandas={len(pd_top10)}"
    )
    assert sql_df["city_state"].tolist() == pd_top10["city_state"].tolist(), (
        f"Priority city ordering mismatch!\nSQL:    {sql_df['city_state'].tolist()}\n"
        f"Pandas: {pd_top10['city_state'].tolist()}"
    )
    assert sql_df["total_orders"].tolist() == pd_top10["total_orders"].tolist()
    assert sql_df["late_orders"].tolist() == pd_top10["late_orders"].tolist()

    for idx in range(10):
        city = pd_top10.loc[idx, "city_state"]
        assert_close(
            f"City[{city}].late_rate_pct",
            sql_df.loc[idx, "late_rate_pct"],
            pd_top10.loc[idx, "late_rate_pct"],
            tol=0.001,
        )
        assert_close(
            f"City[{city}].median_delivery_days",
            sql_df.loc[idx, "median_delivery_days"],
            pd_top10.loc[idx, "median_delivery_days"],
            tol=0.001,
        )
        assert_close(
            f"City[{city}].avg_rating",
            sql_df.loc[idx, "avg_rating"],
            pd_top10.loc[idx, "avg_rating"],
            tol=0.001,
        )
        assert_close(
            f"City[{city}].avg_rating_when_late",
            sql_df.loc[idx, "avg_rating_when_late"],
            pd_top10.loc[idx, "avg_rating_when_late"],
            tol=0.001,
        )
        assert_close(
            f"City[{city}].share_of_all_delays_pct",
            sql_df.loc[idx, "share_of_all_delays_pct"],
            pd_top10.loc[idx, "share_of_all_delays_pct"],
            tol=0.001,
        )
        assert_close(
            f"City[{city}].platform_rating_lift",
            sql_df.loc[idx, "platform_rating_lift"],
            pd_top10.loc[idx, "platform_rating_lift"],
            tol=0.0001,
        )

    combined_delay_share_sql = float(sql_df["share_of_all_delays_pct"].sum())
    combined_delay_share_pd = float(pd_top10["share_of_all_delays_pct"].sum())
    combined_lift_sql = float(sql_df["platform_rating_lift"].sum())
    combined_lift_pd = float(pd_top10["platform_rating_lift"].sum())

    assert_close("Top10.combined_delay_share_pct", combined_delay_share_sql, combined_delay_share_pd, tol=0.01)
    assert_close("Top10.combined_platform_rating_lift", combined_lift_sql, combined_lift_pd, tol=0.0005)

    print("\n[3/4] 03_priority_bottlenecks.sql — PASS (SQL vs. Pandas reconciled)")
    print(
        f"  Combined Top 10 Impact: {combined_delay_share_sql:.2f}% of all delays "
        f"({int(sql_df['late_orders'].sum()):,} / {total_late:,}) | "
        f"Platform Rating Lift: +{combined_lift_sql:.4f} (displayed as +{combined_lift_sql:.3f})"
    )
    for rank, city, orders, late, rate, med, share, lift in zip(
        sql_df["priority_rank"],
        sql_df["city_state"],
        sql_df["total_orders"],
        sql_df["late_orders"],
        sql_df["late_rate_pct"],
        sql_df["median_delivery_days"],
        sql_df["share_of_all_delays_pct"],
        sql_df["platform_rating_lift"],
    ):
        print(
            f"    {int(rank):>2}. {city:<20} {int(orders):>6,} orders | "
            f"{int(late):>3} late ({rate:>5.2f}%) | med {med:>4.1f}d | "
            f"{share:>5.2f}% delays | +{lift:.4f} lift"
        )


def reconcile_monthly_trend(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    """Run 04_monthly_revenue_trend.sql and assert exact reconciliation with Pandas."""
    sql_df = run_sql_file(conn, SQL_DIR / "04_monthly_revenue_trend.sql")

    pd_df = (
        df.groupby("purchase_month", as_index=False)
        .agg(
            unique_orders=("order_id", "nunique"),
            items_sold=("order_item_id", "count"),
            gross_revenue_brl=("total_item_value", "sum"),
        )
        .sort_values("purchase_month")
        .reset_index(drop=True)
    )
    pd_df["avg_order_value_brl"] = pd_df["gross_revenue_brl"] / pd_df["unique_orders"]
    pd_df["mom_revenue_growth_pct"] = pd_df["gross_revenue_brl"].pct_change() * 100.0
    max_rev = pd_df["gross_revenue_brl"].max()
    pd_df["is_peak_month"] = (pd_df["gross_revenue_brl"] == max_rev).astype(int)

    assert len(sql_df) == len(pd_df), (
        f"Monthly count mismatch: SQL={len(sql_df)} vs Pandas={len(pd_df)}"
    )
    assert sql_df["purchase_month"].tolist() == pd_df["purchase_month"].tolist()
    assert sql_df["unique_orders"].tolist() == pd_df["unique_orders"].tolist()
    assert sql_df["items_sold"].tolist() == pd_df["items_sold"].tolist()
    assert sql_df["is_peak_month"].tolist() == pd_df["is_peak_month"].tolist()

    for idx in range(len(pd_df)):
        m = pd_df.loc[idx, "purchase_month"]
        assert_close(
            f"Monthly[{m}].gross_revenue_brl",
            sql_df.loc[idx, "gross_revenue_brl"],
            pd_df.loc[idx, "gross_revenue_brl"],
            tol=0.01,
        )
        assert_close(
            f"Monthly[{m}].avg_order_value_brl",
            sql_df.loc[idx, "avg_order_value_brl"],
            pd_df.loc[idx, "avg_order_value_brl"],
            tol=0.01,
        )
        assert_close(
            f"Monthly[{m}].mom_revenue_growth_pct",
            sql_df.loc[idx, "mom_revenue_growth_pct"],
            pd_df.loc[idx, "mom_revenue_growth_pct"],
            tol=0.01,
        )

    assert_close(
        "Monthly.sum_revenue_brl",
        float(sql_df["gross_revenue_brl"].sum()),
        float(df["total_item_value"].sum()),
        tol=0.05,
    )
    assert int(sql_df["unique_orders"].sum()) == int(df["order_id"].nunique())

    peak = sql_df.loc[sql_df["is_peak_month"] == 1].iloc[0]
    assert peak["purchase_month"] == "2017-11", (
        f"Expected Nov 2017 peak month, got {peak['purchase_month']}"
    )

    print("\n[4/4] 04_monthly_revenue_trend.sql — PASS (SQL vs. Pandas reconciled)")
    print(
        f"  Months covered: {len(sql_df)} ({sql_df['purchase_month'].iloc[0]} to "
        f"{sql_df['purchase_month'].iloc[-1]}) | Total Revenue: "
        f"R$ {sql_df['gross_revenue_brl'].sum():,.2f} | Total Orders: "
        f"{int(sql_df['unique_orders'].sum()):,}"
    )
    print(
        f"  Peak Month: {peak['purchase_month']} — R$ {peak['gross_revenue_brl']:,.2f} "
        f"({int(peak['unique_orders']):,} orders, AOV R$ {peak['avg_order_value_brl']:,.2f}, "
        f"MoM {peak['mom_revenue_growth_pct']:+.2f}%)"
    )


def run_optional_raw_grain_check(cleaned_df: pd.DataFrame) -> None:
    """Optionally verify raw CSVs reconcile to cleaned item/order/revenue grain."""
    required_raw = (
        "olist_orders_dataset.csv",
        "olist_order_items_dataset.csv",
        "olist_order_reviews_dataset.csv",
    )
    if not RAW_DIR.exists() or not all((RAW_DIR / f).exists() for f in required_raw):
        print(
            "\n[Optional] Raw CSV grain check skipped (`data/raw/` not present locally — "
            "expected on public GitHub clones)."
        )
        return

    orders = pd.read_csv(
        RAW_DIR / "olist_orders_dataset.csv",
        usecols=[
            "order_id",
            "order_status",
            "order_purchase_timestamp",
            "order_delivered_customer_date",
        ],
    )
    order_items = pd.read_csv(
        RAW_DIR / "olist_order_items_dataset.csv",
        usecols=["order_id", "order_item_id", "price", "freight_value"],
    )
    reviews = pd.read_csv(
        RAW_DIR / "olist_order_reviews_dataset.csv",
        usecols=["order_id", "review_score"],
    )

    reviews_dedup = reviews.groupby("order_id", as_index=False)["review_score"].mean()
    merged = (
        order_items.merge(orders, on="order_id", how="left", validate="m:1")
        .merge(reviews_dedup, on="order_id", how="left", validate="m:1")
    )
    assert len(merged) == len(order_items), "Raw merge inflated row count!"

    delivered = merged[merged["order_status"] == "delivered"].dropna(
        subset=["order_delivered_customer_date"]
    ).copy()
    purchase_day = pd.to_datetime(delivered["order_purchase_timestamp"]).dt.normalize()
    delivered_day = pd.to_datetime(delivered["order_delivered_customer_date"]).dt.normalize()
    delivered = delivered[(delivered_day - purchase_day).dt.days >= 0]

    raw_items = len(delivered)
    raw_orders = int(delivered["order_id"].nunique())
    raw_revenue = float((delivered["price"] + delivered["freight_value"]).sum())

    assert raw_items == len(cleaned_df) == 110_189, (
        f"Raw vs cleaned items mismatch: {raw_items} vs {len(cleaned_df)}"
    )
    assert raw_orders == int(cleaned_df["order_id"].nunique()) == 96_470, (
        f"Raw vs cleaned orders mismatch: {raw_orders} vs {cleaned_df['order_id'].nunique()}"
    )
    assert_close(
        "Raw.gross_revenue_brl",
        raw_revenue,
        float(cleaned_df["total_item_value"].sum()),
        tol=0.01,
    )

    print(
        "\n[Optional] Raw CSV grain check — PASS "
        f"(raw delivered items: {raw_items:,} | unique orders: {raw_orders:,} | "
        f"gross revenue: R$ {raw_revenue:,.2f})"
    )


def main() -> int:
    print("=" * 72)
    print("OLIST ANALYTICS — SQL LAYER BUILD & PANDAS RECONCILIATION")
    print("=" * 72)

    df = load_cleaned_dataset()
    conn = build_sqlite_star_schema(df, DB_PATH)
    try:
        reconcile_kpis(conn, df)
        reconcile_pareto(conn, df)
        reconcile_priority_cities(conn, df)
        reconcile_monthly_trend(conn, df)
        run_optional_raw_grain_check(df)
    finally:
        conn.close()

    print("\n" + "=" * 72)
    print("ALL SQL <-> PANDAS RECONCILIATION CHECKS PASSED (0 discrepancies).")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
