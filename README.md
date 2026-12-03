# Olist E-Commerce: Revenue, Logistics & Customer Satisfaction Dashboard

An end-to-end analytics project turning 6 raw Brazilian e-commerce (Olist) CSV tables into a cleaned dataset, statistical EDA, and an interactive **Streamlit + Plotly** executive dashboard with a live **What-If Logistics Impact Simulator**.

---

## Executive Decision Brief

### 1. The Problem
- Across **96,470 delivered orders** (`110,189` items, **`R$ 15.42M`** gross sales, **`R$ 159.83`** AOV from Sep 2016 – Aug 2018), late deliveries make up just **6.66%** of reviewed orders (`6,381` orders) — yet they generate **23.2% of all negative (1–3★) reviews** and **36.8% of all 1★ reviews**.
- Customer ratings collapse from **4.29★** on-time to **2.27★** when late, and plummet to **1.70★** when orders arrive **8+ days late** (`2,781` orders).
- A Welch's two-sample *t*-test confirms this **2.02-star drop** is statistically significant (`t = 100.74`, `p < 0.0001`).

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

*Methodology: Item-level financials (`110,189` rows) are kept separate from order-level logistics/reviews (`96,470` unique orders; `95,824` reviewed) to prevent multi-item double-counting. Timestamps are normalized to calendar days so clock time never creates false late flags. Missing review scores (`827` rows) are retained as `NaN` so real revenue is preserved.*

---

## Project Structure

```text
olist-analytics-dashboard/
├── data/
│   ├── raw/                              # Raw Kaggle Olist CSVs (gitignored)
│   └── cleaned/
│       ├── olist_cleaned.csv             # Analysis-ready item-level dataset
│       └── olist_cleaned.parquet         # Fast columnar copy for Streamlit
├── notebooks/
│   ├── 01_cleaning_and_audit.ipynb       # Raw audit & ETL cleaning walkthrough
│   └── 02_eda_analysis.ipynb             # EDA, Plotly charts, t-test & simulator
├── clean_data.py                         # Standalone reproducible ETL script
├── app.py                                # Interactive Streamlit + Plotly dashboard
├── requirements.txt                      # Python dependencies
├── .gitignore
└── README.md
```

---

## Quick Start

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **(Optional) Re-run the ETL pipeline from raw CSVs:**
   ```bash
   python clean_data.py
   ```
3. **Launch the interactive dashboard:**
   ```bash
   streamlit run app.py
   ```

---

## Dashboard Features (`app.py`)
- **Sidebar Filters:** Date range, customer state, and product category filters with empty-state protection.
- **Executive KPI Bar:** Gross Revenue (`R$`), Unique Orders, AOV, Order-Level Late Rate, and Avg Review Score.
- **Revenue & Categories Tab:** Monthly revenue trend (highlighting the Nov 2017 Black Friday peak) + Top 10 categories with Pareto 80/20 concentration callout (`18` of `74` categories drive `80%` of revenue).
- **Delivery & Ratings Impact Tab:** Punctuality buckets vs. review score, live Welch's *t*-test proof, and state-level bottleneck chart.
- **What-If Impact Simulator Tab:** Interactive sliders to model delay reduction (`0%–100%`) across the Top `N` priority cities and see projected rating lift and preventable negative reviews in real time.
