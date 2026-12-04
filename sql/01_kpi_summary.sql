-- =============================================================================
-- 01_kpi_summary.sql
-- Executive KPI Summary (Grain-Safe Item vs. Order Separation)
-- =============================================================================
-- Purpose:
--   Compute headline revenue, volume, AOV, delivery punctuality, and customer
--   review metrics across the Olist delivered dataset (Sep 2016 - Aug 2018).
--
-- Grain Guard:
--   - item_metrics aggregates at the order-item grain (110,189 rows) so
--     financial totals (price + freight_value) reflect every delivered item.
--   - order_metrics aggregates at the unique-order grain (96,470 rows) so
--     late rates and review averages are never skewed by multi-item orders.
--   - Missing review_score values remain NULL and are excluded only inside
--     review-based calculations (95,824 reviewed orders).
-- =============================================================================

WITH item_metrics AS (
    SELECT
        COUNT(*)                           AS total_items,
        COUNT(DISTINCT p.product_category) AS active_categories,
        SUM(oi.total_item_value)           AS gross_revenue_raw
    FROM order_items AS oi
    INNER JOIN orders AS o
        ON oi.order_id = o.order_id
    INNER JOIN products AS p
        ON oi.product_id = p.product_id
    WHERE o.purchase_date >= '2016-09-01'
      AND o.purchase_date <  '2018-09-01'
),
order_metrics AS (
    SELECT
        COUNT(*) AS unique_orders,
        COUNT(o.review_score) AS reviewed_orders,
        SUM(o.is_late) AS late_orders_all,
        AVG(CAST(o.is_late AS REAL)) * 100.0 AS late_rate_all_pct,
        SUM(
            CASE
                WHEN o.review_score IS NOT NULL AND o.is_late = 1 THEN 1
                ELSE 0
            END
        ) AS late_orders_reviewed,
        AVG(
            CASE
                WHEN o.review_score IS NOT NULL THEN CAST(o.is_late AS REAL)
            END
        ) * 100.0 AS late_rate_reviewed_pct,
        AVG(o.review_score) AS avg_review_overall,
        AVG(CASE WHEN o.is_late = 0 THEN o.review_score END) AS avg_review_on_time,
        AVG(CASE WHEN o.is_late = 1 THEN o.review_score END) AS avg_review_late,
        SUM(
            CASE
                WHEN o.review_score IS NOT NULL AND o.delay_days >= 8 THEN 1
                ELSE 0
            END
        ) AS severe_late_reviewed_orders_8plus,
        AVG(CASE WHEN o.delay_days >= 8 THEN o.review_score END) AS avg_review_8plus_days_late
    FROM orders AS o
    WHERE o.purchase_date >= '2016-09-01'
      AND o.purchase_date <  '2018-09-01'
)
SELECT
    im.total_items,
    om.unique_orders,
    om.reviewed_orders,
    im.active_categories,
    ROUND(im.gross_revenue_raw, 2)                        AS gross_revenue_brl,
    ROUND(im.gross_revenue_raw / om.unique_orders, 2)     AS avg_order_value_brl,
    om.late_orders_all,
    ROUND(om.late_rate_all_pct, 4)                        AS late_rate_all_pct,
    om.late_orders_reviewed,
    ROUND(om.late_rate_reviewed_pct, 4)                   AS late_rate_reviewed_pct,
    ROUND(om.avg_review_overall, 4)                       AS avg_review_overall,
    ROUND(om.avg_review_on_time, 4)                       AS avg_review_on_time,
    ROUND(om.avg_review_late, 4)                          AS avg_review_late,
    ROUND(om.avg_review_on_time - om.avg_review_late, 4)  AS rating_drop_late_vs_on_time,
    om.severe_late_reviewed_orders_8plus,
    ROUND(om.avg_review_8plus_days_late, 4)               AS avg_review_8plus_days_late
FROM item_metrics AS im
CROSS JOIN order_metrics AS om;
