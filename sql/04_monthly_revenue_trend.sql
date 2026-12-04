-- =============================================================================
-- 04_monthly_revenue_trend.sql
-- Monthly Gross Revenue, Order Volume, AOV & MoM Growth Trend
-- =============================================================================
-- Purpose:
--   Track monthly gross revenue (R$), unique delivered orders, Average Order
--   Value (AOV), and Month-over-Month (MoM) revenue growth % via LAG(),
--   explicitly flagging the peak revenue month (Nov 2017 Black Friday).
--
-- Performance / Sargability & Data Note:
--   - Filters on indexed ISO date column `o.purchase_date` without wrapping the
--     column in SQL functions.
--   - Note: `2016-11` has zero delivered orders in Olist, so `2016-12` MoM
--     compares against `2016-10` during the sparse 2016 pilot period.
-- =============================================================================

WITH monthly_sales AS (
    SELECT
        o.purchase_month,
        COUNT(DISTINCT o.order_id) AS unique_orders,
        COUNT(*)                   AS items_sold,
        SUM(oi.total_item_value)   AS gross_revenue_raw
    FROM order_items AS oi
    INNER JOIN orders AS o
        ON oi.order_id = o.order_id
    WHERE o.purchase_date >= '2016-09-01'
      AND o.purchase_date <  '2018-09-01'
    GROUP BY o.purchase_month
),
monthly_windowed AS (
    SELECT
        ms.purchase_month,
        ms.unique_orders,
        ms.items_sold,
        ms.gross_revenue_raw,
        ms.gross_revenue_raw / ms.unique_orders AS avg_order_value_raw,
        LAG(ms.gross_revenue_raw) OVER (
            ORDER BY ms.purchase_month ASC
        ) AS prev_month_revenue_raw,
        MAX(ms.gross_revenue_raw) OVER () AS peak_revenue_raw,
        DENSE_RANK() OVER (
            ORDER BY ms.gross_revenue_raw DESC
        ) AS revenue_rank
    FROM monthly_sales AS ms
)
SELECT
    mw.purchase_month,
    mw.unique_orders,
    mw.items_sold,
    ROUND(mw.gross_revenue_raw, 2)   AS gross_revenue_brl,
    ROUND(mw.avg_order_value_raw, 2) AS avg_order_value_brl,
    CASE
        WHEN mw.prev_month_revenue_raw IS NOT NULL
         AND mw.prev_month_revenue_raw > 0
        THEN ROUND(
            (mw.gross_revenue_raw - mw.prev_month_revenue_raw)
            / mw.prev_month_revenue_raw * 100.0,
            2
        )
    END AS mom_revenue_growth_pct,
    mw.revenue_rank,
    CASE
        WHEN mw.gross_revenue_raw = mw.peak_revenue_raw THEN 1
        ELSE 0
    END AS is_peak_month
FROM monthly_windowed AS mw
ORDER BY mw.purchase_month ASC;
