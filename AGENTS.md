# Olist E-Commerce Analytics Dashboard — Project Instructions

## Project Goal
Portfolio & Upwork-style end-to-end analytics deliverable analyzing **what drives revenue, where shipping delays occur, and how late deliveries impact customer review scores** across the Brazilian Olist e-commerce dataset (Sep 2016 – Aug 2018).

## Data Architecture & Grain
- **Raw CSVs:** `data/raw/` (read-only, 6 core tables used: `order_items`, `orders`, `customers`, `products`, `product_category_name_translation`, `order_reviews`; `geolocation`, `sellers`, `order_payments` intentionally deferred for v1).
- **Cleaned Dataset:** `data/cleaned/olist_cleaned.csv` and `data/cleaned/olist_cleaned.parquet` (`110,189` rows x `20` columns).
- **Table Grain:** `1 row = 1 delivered order item` (composite key: `order_id + order_item_id`).
- **Order-Level View:** Deduplicate via `df.drop_duplicates(subset="order_id")` (`96,470` unique orders; `95,824` reviewed orders) before calculating order counts, late rates, delivery days, or review scores.

## Locked Metric Definitions
- **Currency:** Brazilian Real (`R$`), never `$`.
- **Gross Revenue:** `df["total_item_value"].sum()` (`price + freight_value`, delivered orders only) = `R$ 15,418,394.83`.
- **Unique Orders:** `df["order_id"].nunique()` = `96,470`.
- **AOV:** `Gross Revenue / Unique Orders` = `R$ 159.83`.
- **Late Order (`is_late`):** Calendar-day normalized `(delivered_day - estimated_day).dt.days > 0`.
  - Order-level late rate (all delivered orders): `6.77%`
  - Reviewed-order late rate (basis of rating simulation): `6.66%` (`6,381 / 95,824`)
- **Missing Reviews (`827` item rows):** Retained as `NaN`; never dropped across the full table.

## Context & Memory
- Always consult `.knowledge/corrections.md` before changing ETL, SQL, or metric formulas.
- Record any newly discovered data quirks or client rule changes in `.knowledge/corrections.md`.

## Verification Commands
- **ETL:** `py clean_data.py`
- **SQL Layer & Reconciliation:** `py run_sql_checks.py`
- **Dashboard:** `py -m streamlit run app.py` (or headless `streamlit.testing.v1.AppTest`)
- **Notebooks:** Must execute cleanly with working directory set to `notebooks/`.
