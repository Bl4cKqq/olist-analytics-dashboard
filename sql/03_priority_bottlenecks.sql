-- =============================================================================
-- 03_priority_bottlenecks.sql
-- Top 10 Priority Cities for Delivery SLA Remediation (300+ Reviewed Orders)
-- =============================================================================
-- Purpose:
--   Identify the 10 highest-impact cities (>= 300 reviewed delivered orders)
--   ranked by total late orders descending, computing exact median delivery
--   days in pure SQLite, share of nationwide delays, and projected platform-wide
--   rating lift if late orders in each city achieved on-time rating performance.
--
-- Logic Alignment with app.py (Tab 3) & README.md:
--   - Operates strictly at the reviewed order grain (95,824 orders; 6,381 late).
--   - Exact median via ROW_NUMBER() + COUNT() OVER (handles odd & even counts).
--   - Platform rating lift = late_orders * (platform_on_time_avg - city_late_avg)
--                            / total_reviewed_orders.
-- =============================================================================

WITH reviewed_orders AS (
    SELECT
        o.order_id,
        c.customer_city || ', ' || c.customer_state AS city_state,
        o.delivery_days,
        o.is_late,
        o.review_score
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_key = c.customer_key
    WHERE o.review_score IS NOT NULL
      AND o.purchase_date >= '2016-09-01'
      AND o.purchase_date <  '2018-09-01'
),
platform_baseline AS (
    SELECT
        COUNT(*)                                          AS total_reviewed_orders,
        SUM(ro.is_late)                                   AS total_late_orders,
        AVG(CASE WHEN ro.is_late = 0 THEN ro.review_score END) AS platform_on_time_avg_rating
    FROM reviewed_orders AS ro
),
ordered_deliveries AS (
    SELECT
        ro.city_state,
        ro.delivery_days,
        ROW_NUMBER() OVER (
            PARTITION BY ro.city_state
            ORDER BY ro.delivery_days ASC, ro.order_id ASC
        ) AS rn,
        COUNT(*) OVER (
            PARTITION BY ro.city_state
        ) AS city_order_count
    FROM reviewed_orders AS ro
),
city_medians AS (
    SELECT
        od.city_state,
        AVG(CAST(od.delivery_days AS REAL)) AS median_delivery_days
    FROM ordered_deliveries AS od
    WHERE od.rn IN ((od.city_order_count + 1) / 2, (od.city_order_count + 2) / 2)
    GROUP BY od.city_state
),
city_metrics AS (
    SELECT
        ro.city_state,
        COUNT(*)                                                AS total_orders,
        SUM(ro.is_late)                                         AS late_orders,
        AVG(CAST(ro.is_late AS REAL)) * 100.0                   AS late_rate_pct,
        AVG(ro.review_score)                                    AS avg_rating,
        AVG(CASE WHEN ro.is_late = 1 THEN ro.review_score END)  AS avg_rating_when_late
    FROM reviewed_orders AS ro
    GROUP BY ro.city_state
    HAVING COUNT(*) >= 300
),
ranked_cities AS (
    SELECT
        ROW_NUMBER() OVER (
            ORDER BY cm.late_orders DESC, cm.total_orders DESC, cm.city_state ASC
        ) AS priority_rank,
        DENSE_RANK() OVER (
            ORDER BY cm.late_orders DESC
        ) AS delay_rank_dense,
        cm.city_state,
        cm.total_orders,
        cm.late_orders,
        cm.late_rate_pct,
        med.median_delivery_days,
        cm.avg_rating,
        cm.avg_rating_when_late,
        CAST(cm.late_orders AS REAL) / pb.total_late_orders * 100.0 AS share_of_all_delays_pct,
        CAST(cm.late_orders AS REAL)
            * (
                pb.platform_on_time_avg_rating
                - COALESCE(cm.avg_rating_when_late, pb.platform_on_time_avg_rating)
            )
            / pb.total_reviewed_orders AS platform_rating_lift
    FROM city_metrics AS cm
    INNER JOIN city_medians AS med
        ON cm.city_state = med.city_state
    CROSS JOIN platform_baseline AS pb
)
SELECT
    rc.priority_rank,
    rc.delay_rank_dense,
    rc.city_state,
    rc.total_orders,
    rc.late_orders,
    ROUND(rc.late_rate_pct, 4)            AS late_rate_pct,
    ROUND(rc.median_delivery_days, 1)     AS median_delivery_days,
    ROUND(rc.avg_rating, 4)               AS avg_rating,
    ROUND(rc.avg_rating_when_late, 4)     AS avg_rating_when_late,
    ROUND(rc.share_of_all_delays_pct, 4)  AS share_of_all_delays_pct,
    ROUND(rc.platform_rating_lift, 6)     AS platform_rating_lift
FROM ranked_cities AS rc
WHERE rc.priority_rank <= 10
ORDER BY rc.priority_rank ASC;
