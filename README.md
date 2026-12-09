# Olist E-Commerce: Revenue, Logistics & Customer Satisfaction Dashboard

[![Live Streamlit App](https://img.shields.io/badge/Live%20App-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://olist-analytics-dashboard-ynfafz5u7hkqnnwuiah5je.streamlit.app/)
[![Live Looker Studio BI](https://img.shields.io/badge/Live%20BI-Looker%20Studio-4285F4?logo=looker&logoColor=white)](https://lookerstudio.google.com/reporting/e60a8f46-09e9-4a6c-9ff4-a821e7f35bf8)

An end-to-end analytics project turning 6 raw Brazilian e-commerce (Olist) CSV tables into a cleaned dataset, SQLite SQL analytics layer, statistical EDA, a **Looker Studio** executive BI dashboard (backed by a pre-aggregated additive OLAP cube), and an interactive **Streamlit + Plotly** app with a live **What-If Logistics Impact Simulator**.

**[Open Live Streamlit App →](https://olist-analytics-dashboard-ynfafz5u7hkqnnwuiah5je.streamlit.app/)** &nbsp;|&nbsp; **[Open Live Looker Studio BI Dashboard →](https://lookerstudio.google.com/reporting/e60a8f46-09e9-4a6c-9ff4-a821e7f35bf8)**

---

## Dashboard Preview

### Looker Studio Executive BI Dashboard (1-Page Overview)
![Looker Studio Executive BI Dashboard](assets/05_looker_studio_bi.jpg)

### Streamlit App — Executive KPI Bar & Sidebar Filters
![Olist Executive KPI Overview](assets/01_kpi_overview.png)

### Revenue Trend (Black Friday Peak) & Pareto 80/20 Categories
![Revenue Trend and Pareto 80/20 Categories](assets/02_revenue_pareto.png)

### Delivery Punctuality Impact & State Bottlenecks
![Delivery Delay Impact and State Bottlenecks](assets/03_delivery_impact.png)

### What-If Logistics Impact Simulator (Top Priority Cities)
![What-If Logistics Impact Simulator](assets/04_what_if_simulator.jpg)

---

## Executive Decision Brief

**Decision Summary:** **Prioritize carrier SLA enforcement and delivery-estimate buffers across 10 high-impact Brazilian cities to eliminate 36.5% of nationwide shipping delays and lift platform-wide customer ratings by up to +0.052★.**

### 1. The Problem
- Across **96,470 delivered orders** (`110,189` items, **`R$ 15.42M`** gross sales, **`R$ 159.83`** AOV from Sep 2016 – Aug 2018), late deliveries make up just **6.66%** of reviewed orders (`6,381` orders) — yet they generate **23.2% of all negative (1–3★) reviews** and **36.8% of all 1★ reviews**.
- Customer ratings collapse from **4.29★** on-time to **2.27★** when late, and plummet to **1.70★** when orders arrive **8+ days late** (`2,781` orders) — a **2.02-star penalty** confirmed at **>99.99% statistical confidence**.

### 2. What Happens If We Fix It?
- **Scenario A (Eliminate 8+ day severe delays):** Overall platform rating rises from **4.16★ → 4.23★** (`+0.08★`, or `+1.81%`).
- **Scenario B (Eliminate all late deliveries):** Overall platform rating rises from **4.16★ → 4.29★** (`+0.13★`, or `+3.23%`), eliminating approximately **3,568 preventable 1–3★ reviews** (**-17.7%** of all negative reviews).

### 3. Prioritized Action Plan (Top 10 Cities)
Focusing carrier SLAs and fulfillment buffers on just **10 major cities** (`300+` reviewed orders each) solves **36.5% of all late deliveries nationwide** and lifts company-wide ratings by **+0.052★**:

| Priority City | Total Orders | Late Orders | Late Rate | Median Delivery | Share of All Delays |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sao Paulo, SP | 14,947 | 699 | 4.68% | 6.0 days | 10.95% |
| Rio De Janeiro, RJ | 6,530 | 690 | 10.57% | 12.0 days | 10.81% |
| Salvador, BA | 1,172 | 166 | 14.16% | 17.0 days | 2.60% |
| Belo Horizonte, MG | 2,681 | 135 | 5.04% | 9.0 days | 2.12% |
| Porto Alegre, RS | 1,335 | 133 | 9.96% | 13.0 days | 2.08% |
| Brasilia, DF | 2,061 | 118 | 5.73% | 11.0 days | 1.85% |
| Campinas, SP | 1,394 | 115 | 8.25% | 8.0 days | 1.80% |
| Niteroi, RJ | 821 | 94 | 11.45% | 11.0 days | 1.47% |
| Fortaleza, CE | 614 | 93 | 15.15% | 17.0 days | 1.46% |
| Sao Goncalo, RJ | 379 | 83 | 21.90% | 15.0 days | 1.30% |

**Targeted Operational Playbooks:**
- **Greater Rio Corridor (Rio de Janeiro, Niteroi, Sao Goncalo — `13.6%` of all delays):** Audit regional carrier handoffs and hub bottlenecks; introduce backup last-mile partners and SLA penalties.
- **Long-Haul Northeast (Salvador, Fortaleza — `14.2%–15.2%` late rates, `17`-day medians):** Add `+3–5` day delivery-estimate (ETA) buffers on cross-region lanes so checkout promises match actual transit times.
- **High-Volume Core (Sao Paulo, Belo Horizonte, Campinas, Porto Alegre, Brasilia — `18.8%` of all delays):** Tighten seller-to-carrier dispatch SLAs where moderate late rates (`4.7%–10.0%`) generate high absolute delay counts.

*Trade-off: Adding `+3–5` day ETA buffers protects customer ratings at zero freight cost, but should be A/B tested against checkout conversion before full rollout.*

*Methodology & Key Caveats: Financial totals reflect delivered orders only (`2,453` non-delivered items and `8` delivered items missing delivery timestamps are excluded, leaving `110,189` items across `96,470` unique orders). Item-level financials are kept separate from order-level logistics/reviews to prevent multi-item double-counting, and timestamps are normalized to calendar days so clock time never creates false late flags. Order-level late rate is `6.77%` across all delivered orders vs. `6.66%` (`6,381 / 95,824`) on reviewed orders; the `646` unreviewed delivered orders (`827` item rows, kept as `NaN` to preserve real revenue) exhibit a `23.7%` late rate, indicating non-response bias among delayed customers. The `2.02`-star penalty is verified via Welch's two-sample t-test (`t = 100.74`, `p < 0.0001`). Simulation lift figures are upper-bound observational counterfactuals assuming eliminated delays recover to the on-time rating baseline without isolating non-delivery factors (such as product quality). Early 2016 pilot months (`2016-09` to `2016-12`) have sparse volume, including zero delivered orders in `2016-11`.*

---

## Project Structure

```text
olist-analytics-dashboard/
├── assets/                               # Dashboard preview screenshots for README
├── bi/                                   # Grain-safe BI exports & Looker Studio build guide
├── data/
│   ├── raw/                              # Raw Kaggle Olist CSVs (gitignored)
│   ├── cleaned/
│   │   ├── olist_cleaned.csv             # Analysis-ready item-level dataset
│   │   └── olist_cleaned.parquet         # Fast columnar copy for Streamlit
│   └── analytics.db                      # Local SQLite star schema (gitignored, built on run)
├── sql/
│   ├── 01_kpi_summary.sql                # Grain-safe headline KPIs (item vs. order CTEs)
│   ├── 02_pareto_categories.sql          # Category Pareto 80/20 via window functions
│   ├── 03_priority_bottlenecks.sql       # Top 10 priority cities, SQL median & rating lift
│   └── 04_monthly_revenue_trend.sql      # Monthly revenue, AOV & MoM growth via LAG()
├── notebooks/
│   ├── 01_cleaning_and_audit.ipynb       # Raw audit & ETL cleaning walkthrough
│   └── 02_eda_analysis.ipynb             # EDA, Plotly charts, t-test & simulator
├── clean_data.py                         # Standalone reproducible ETL script
├── run_sql_checks.py                     # SQLite star-schema builder & SQL-vs-Pandas reconciler
├── export_bi_tables.py                   # Additive OLAP cube & BI table exporter for Looker Studio
├── app.py                                # Interactive Streamlit + Plotly dashboard
├── requirements.txt                      # Python dependencies
├── .gitignore
└── README.md
```

---

## Quick Start

Requires **Python 3.10+**. The cleaned dataset (`data/cleaned/`) is committed so the SQL verification suite and interactive dashboard run immediately out of the box on any fresh clone.

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Build the SQLite star schema & reconcile SQL queries against Pandas:**
   ```bash
   python run_sql_checks.py
   ```
3. **Launch the interactive dashboard:**
   ```bash
   streamlit run app.py
   ```
4. **(Optional) Re-run the ETL pipeline from raw Kaggle CSVs:**
   Download the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) into `data/raw/`, then run:
   ```bash
   python clean_data.py
   ```

---

## Dataset Attribution & Scope
- **Source:** [Kaggle — Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (100k anonymized real commercial orders in Brazil, Sep 2016 – Aug 2018).
- **Tables Used (v1):** `orders`, `order_items`, `customers`, `products`, `product_category_name_translation`, and `order_reviews`.
- **Intentionally Deferred for v1:** `geolocation`, `sellers`, and `order_payments` (available as next-phase extensions for seller-level SLA scoring and payment installment analysis).

---

## SQL Analytics Layer (`sql/` + `run_sql_checks.py`)
A zero-dependency local **SQLite (`sqlite3`)** analytics layer normalizes `olist_cleaned` into a verified star schema (`orders`, `order_items`, `products`, `customers` with primary/foreign keys and indexes) and cross-verifies every SQL metric against Python/Pandas within `<= 0.01` tolerance:
- **`sql/01_kpi_summary.sql`** — Separates item-level financials (`110,189` items, `R$ 15,418,394.83`) from order-level logistics & review metrics (`96,470` orders, `6.77%` overall late rate, `6.66%` reviewed late rate, `4.29★` on-time vs. `2.27★` late, `1.70★` at 8+ days late) using dedicated CTEs to prevent grain inflation.
- **`sql/02_pareto_categories.sql`** — Uses `DENSE_RANK()`, running `SUM() OVER (...)`, and `LAG()` window functions across all `74` categories to identify the `18` core categories (`24.3%`) driving `80%+` of gross revenue.
- **`sql/03_priority_bottlenecks.sql`** — Computes exact median delivery days in pure SQLite (`ROW_NUMBER()` + `COUNT() OVER`), ranks the Top 10 cities (`300+` reviewed orders) by late volume, and calculates nationwide delay share (`36.5%` combined) and platform rating lift (`+0.052★` combined).
- **`sql/04_monthly_revenue_trend.sql`** — Uses sargable date bounds on `purchase_date` and `LAG()` to track monthly gross revenue, orders, AOV, and MoM growth, flagging the **Nov 2017** Black Friday peak (`R$ 1,153,229.37`, `7,288` orders, `+53.54%` MoM).

---

## Dashboard Features (`app.py`)
- **Sidebar Filters:** Date range, customer state, and product category filters with empty-state protection.
- **Executive KPI Bar:** Gross Revenue (`R$`), Unique Orders, AOV, Order-Level Late Rate, and Avg Review Score.
- **Revenue & Categories Tab:** Monthly revenue trend (highlighting the Nov 2017 Black Friday peak) + Top 10 categories with Pareto 80/20 concentration callout (`18` of `74` categories drive `80%` of revenue).
- **Delivery & Ratings Impact Tab:** Punctuality buckets vs. review score, live Welch's *t*-test proof, and state-level bottleneck chart.
- **What-If Impact Simulator Tab:** Interactive sliders to model delay reduction (`0%–100%`) across the Top `N` priority cities and see projected rating lift and preventable negative reviews in real time.
