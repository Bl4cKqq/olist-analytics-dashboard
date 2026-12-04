-- =============================================================================
-- 02_pareto_categories.sql
-- Product Category Revenue & Pareto 80/20 Concentration Analysis
-- =============================================================================
-- Purpose:
--   Rank all 74 product categories by gross revenue (R$), compute each
--   category's revenue share and cumulative share via window functions, and
--   flag the top categories that together cross 80% of gross revenue (18/74).
--
-- Logic Alignment with app.py:
--   - A category belongs to the Pareto 80% core (`in_pareto_80 = 1`) when the
--     prior category's cumulative revenue share is <= 80% (capturing all
--     categories up to and including the threshold-crossing category).
--   - AVG(o.review_score) here is item-weighted within each category (matching
--     app.py Tab 1), whereas 01_kpi_summary.sql computes order-weighted ratings.
-- =============================================================================

WITH category_sales AS (
    SELECT
        p.product_category,
        COUNT(*)                         AS items_sold,
        COUNT(DISTINCT oi.order_id)      AS unique_orders,
        SUM(oi.total_item_value)         AS revenue_raw,
        AVG(o.review_score)              AS avg_review_score
    FROM order_items AS oi
    INNER JOIN products AS p
        ON oi.product_id = p.product_id
    INNER JOIN orders AS o
        ON oi.order_id = o.order_id
    WHERE o.purchase_date >= '2016-09-01'
      AND o.purchase_date <  '2018-09-01'
    GROUP BY p.product_category
),
category_pareto AS (
    SELECT
        DENSE_RANK() OVER (
            ORDER BY cs.revenue_raw DESC, cs.product_category ASC
        ) AS revenue_rank,
        cs.product_category,
        cs.items_sold,
        cs.unique_orders,
        cs.revenue_raw,
        cs.avg_review_score,
        SUM(cs.revenue_raw) OVER () AS total_revenue_raw,
        SUM(cs.revenue_raw) OVER (
            ORDER BY cs.revenue_raw DESC, cs.product_category ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cumulative_revenue_raw
    FROM category_sales AS cs
),
category_shares AS (
    SELECT
        cp.revenue_rank,
        cp.product_category,
        cp.items_sold,
        cp.unique_orders,
        cp.revenue_raw,
        cp.avg_review_score,
        cp.revenue_raw / cp.total_revenue_raw            AS revenue_share,
        cp.cumulative_revenue_raw / cp.total_revenue_raw AS cumulative_share
    FROM category_pareto AS cp
)
SELECT
    cs.revenue_rank,
    cs.product_category,
    cs.items_sold,
    cs.unique_orders,
    ROUND(cs.revenue_raw, 2)             AS gross_revenue_brl,
    ROUND(cs.avg_review_score, 4)        AS avg_review_score,
    ROUND(cs.revenue_share * 100.0, 4)   AS revenue_share_pct,
    ROUND(cs.cumulative_share * 100.0, 4) AS cumulative_share_pct,
    CASE
        WHEN COALESCE(
            LAG(cs.cumulative_share) OVER (
                ORDER BY cs.revenue_raw DESC, cs.product_category ASC
            ),
            0.0
        ) <= 0.80 THEN 1
        ELSE 0
    END AS in_pareto_80
FROM category_shares AS cs
ORDER BY cs.revenue_rank ASC, cs.product_category ASC;
