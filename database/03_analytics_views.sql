-- =====================================================================
-- ANALYTICS LAYER  (re-created after every pipeline run)
-- Plain views for cheap aggregates, MATERIALIZED views for per-customer /
-- per-product tables that the API, ML and Power BI read often.
--
-- Conventions
--   * Revenue  = item price + freight of completed orders (not canceled/unavailable)
--   * Period   = analysis period 2017-01-01 .. 2018-08-31 unless stated
--   * Snapshot = 2018-09-01: "today" for recency / churn calculations
-- =====================================================================

DROP SCHEMA IF EXISTS analytics CASCADE;
CREATE SCHEMA analytics;
GRANT USAGE ON SCHEMA analytics TO cbi_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA analytics GRANT SELECT ON TABLES TO cbi_readonly;

-- ---------------------------------------------------------------- settings
CREATE VIEW analytics.settings AS
SELECT DATE '2018-09-01' AS snapshot_date,
       DATE '2017-01-01' AS period_start,
       DATE '2018-08-31' AS period_end,
       DATE '2018-08-21' AS data_complete_until;   -- Olist extract tails off after this day

-- Base: completed orders in the analysis period, with customer geography
CREATE VIEW analytics.orders_completed AS
SELECT o.*, c.state_code, r.region_name, d.year, d.month, d.year_month, d.day_of_week,
       d.day_name, d.is_weekend, d.holiday_name
FROM core.fact_order o
JOIN core.dim_customer c USING (customer_key)
JOIN core.dim_region   r USING (state_code)
JOIN core.dim_date     d ON d.date_key = o.purchase_date
WHERE o.is_completed AND o.in_analysis_period;

-- ================================================================ SALES
-- Headline KPI card values (one row)
CREATE VIEW analytics.kpi_overview AS
WITH o AS (SELECT * FROM analytics.orders_completed),
     cust AS (SELECT customer_key, count(*) n FROM o GROUP BY 1),
     ret AS (SELECT count(*) n, sum(refund_amount) refund FROM core.fact_return r
             JOIN o USING (order_id))
SELECT
    round(sum(o.order_value), 2)                                       AS revenue,
    round(sum(o.items_value), 2)                                       AS product_revenue,
    round(sum(o.gross_profit), 2)                                      AS gross_profit,
    round(100 * sum(o.gross_profit) / nullif(sum(o.items_value), 0), 2) AS gross_margin_pct,
    count(*)                                                            AS orders,
    (SELECT count(*) FROM cust)                                         AS customers,
    round(avg(o.order_value), 2)                                       AS avg_order_value,
    sum(o.items_count)                                                  AS items_sold,
    round(100.0 * (SELECT count(*) FROM cust WHERE n > 1) / (SELECT count(*) FROM cust), 2)
                                                                        AS repeat_customer_pct,
    round(avg(o.review_score), 2)                                       AS avg_review_score,
    round(100 * avg(o.is_late::int), 2)                                 AS late_delivery_pct,
    round(avg(o.delivery_days), 1)                                      AS avg_delivery_days,
    round(100.0 * (SELECT n FROM ret) / sum(o.items_count), 2)          AS return_rate_pct,
    round((SELECT refund FROM ret), 2)                                  AS refunds
FROM o;

CREATE VIEW analytics.sales_daily AS
SELECT purchase_date AS date, count(*) AS orders, count(DISTINCT customer_key) AS customers,
       sum(items_count) AS items, round(sum(order_value), 2) AS revenue,
       round(sum(gross_profit), 2) AS gross_profit
FROM analytics.orders_completed
GROUP BY 1;

CREATE VIEW analytics.sales_monthly AS
WITH first_order AS (
    SELECT customer_key, min(purchase_ts) AS first_ts FROM core.fact_order WHERE is_completed GROUP BY 1
), m AS (
    SELECT o.year_month,
           count(*) AS orders,
           count(DISTINCT o.customer_key) AS customers,
           count(DISTINCT o.customer_key) FILTER (WHERE date_trunc('month', f.first_ts) = date_trunc('month', o.purchase_ts)) AS new_customers,
           sum(o.items_count) AS items,
           round(sum(o.order_value), 2) AS revenue,
           round(sum(o.gross_profit), 2) AS gross_profit,
           round(avg(o.order_value), 2) AS avg_order_value
    FROM analytics.orders_completed o JOIN first_order f USING (customer_key)
    GROUP BY 1
)
SELECT m.*,
       customers - new_customers AS returning_customers,
       (to_date(year_month, 'YYYY-MM') + interval '1 month' - interval '1 day')::date
           <= (SELECT data_complete_until FROM analytics.settings) AS is_complete_month,
       round(100 * (revenue / nullif(lag(revenue) OVER w, 0) - 1), 2)     AS revenue_mom_growth_pct,
       round(100 * (revenue / nullif(lag(revenue, 12) OVER w, 0) - 1), 2) AS revenue_yoy_growth_pct
FROM m WINDOW w AS (ORDER BY year_month)
ORDER BY year_month;

CREATE VIEW analytics.sales_by_region AS
SELECT o.state_code, r.state_name, o.region_name,
       count(*) AS orders, count(DISTINCT customer_key) AS customers,
       round(sum(order_value), 2) AS revenue,
       round(100 * sum(order_value) / sum(sum(order_value)) OVER (), 2) AS revenue_share_pct,
       round(avg(order_value), 2) AS avg_order_value,
       round(avg(freight_value), 2) AS avg_freight,
       round(avg(delivery_days), 1) AS avg_delivery_days,
       round(100 * avg(is_late::int), 2) AS late_pct,
       round(avg(review_score), 2) AS avg_review_score
FROM analytics.orders_completed o JOIN core.dim_region r USING (state_code)
GROUP BY 1, 2, 3;

CREATE VIEW analytics.seasonality_weekday_hour AS
SELECT day_of_week, day_name, extract(hour FROM purchase_ts)::int AS hour,
       count(*) AS orders, round(sum(order_value), 2) AS revenue
FROM analytics.orders_completed GROUP BY 1, 2, 3;

CREATE VIEW analytics.holiday_sales AS
SELECT d.date_key AS date, d.holiday_name, coalesce(s.orders, 0) AS orders,
       coalesce(s.revenue, 0) AS revenue,
       round(coalesce(s.revenue, 0) / nullif((SELECT avg(revenue) FROM analytics.sales_daily), 0), 2)
           AS revenue_vs_avg_day
FROM core.dim_date d LEFT JOIN analytics.sales_daily s ON s.date = d.date_key
WHERE d.is_holiday AND d.date_key BETWEEN '2017-01-01' AND '2018-08-31';

-- ================================================================ PRODUCTS
CREATE MATERIALIZED VIEW analytics.product_performance AS
WITH items AS (
    SELECT i.*, o.customer_key, o.review_score
    FROM core.fact_order_item i JOIN analytics.orders_completed o USING (order_id)
), ret AS (
    SELECT product_id, count(*) AS returns FROM core.fact_return GROUP BY 1
)
SELECT p.product_id, p.product_name, p.category,
       count(*)                          AS units_sold,
       count(DISTINCT i.order_id)        AS orders,
       count(DISTINCT i.customer_key)    AS customers,
       round(sum(i.price), 2)            AS revenue,
       round(sum(i.gross_profit), 2)     AS gross_profit,
       round(100 * sum(i.gross_profit) / nullif(sum(i.price), 0), 2) AS margin_pct,
       round(avg(i.price), 2)            AS avg_price,
       round(avg(i.review_score), 2)     AS avg_review_score,
       coalesce(r.returns, 0)            AS returns,
       round(100.0 * coalesce(r.returns, 0) / count(*), 2) AS return_rate_pct,
       rank() OVER (ORDER BY sum(i.price) DESC)        AS revenue_rank,
       rank() OVER (ORDER BY sum(i.gross_profit) DESC) AS profit_rank
FROM items i JOIN core.dim_product p USING (product_id) LEFT JOIN ret r USING (product_id)
GROUP BY p.product_id, p.product_name, p.category, r.returns;
CREATE UNIQUE INDEX ON analytics.product_performance (product_id);

CREATE VIEW analytics.category_performance AS
SELECT category,
       count(DISTINCT product_id) AS products,
       sum(units_sold) AS units_sold,
       round(sum(revenue), 2) AS revenue,
       round(100 * sum(revenue) / sum(sum(revenue)) OVER (), 2) AS revenue_share_pct,
       round(sum(gross_profit), 2) AS gross_profit,
       round(100 * sum(gross_profit) / nullif(sum(revenue), 0), 2) AS margin_pct,
       round(sum(avg_review_score * units_sold) / nullif(sum(units_sold) FILTER (WHERE avg_review_score IS NOT NULL), 0), 2)
           AS avg_review_score,
       round(100.0 * sum(returns) / sum(units_sold), 2) AS return_rate_pct
FROM analytics.product_performance GROUP BY 1;

CREATE VIEW analytics.category_monthly AS
SELECT o.year_month, p.category, count(*) AS units, round(sum(i.price), 2) AS revenue
FROM core.fact_order_item i
JOIN analytics.orders_completed o USING (order_id)
JOIN core.dim_product p USING (product_id)
GROUP BY 1, 2;

-- ================================================================ CUSTOMERS
-- One row per customer with lifetime behaviour up to the snapshot date
CREATE MATERIALIZED VIEW analytics.customer_summary AS
WITH s AS (SELECT * FROM analytics.settings),
o AS (
    SELECT fo.*, row_number() OVER (PARTITION BY customer_key ORDER BY purchase_ts) AS order_seq
    FROM core.fact_order fo, s
    WHERE fo.is_completed AND fo.purchase_ts < s.snapshot_date
),
pay AS (
    SELECT o.customer_key,
           mode() WITHIN GROUP (ORDER BY p.payment_type) AS main_payment_type,
           round(avg(p.installments), 1) AS avg_installments
    FROM core.fact_payment p JOIN o USING (order_id) GROUP BY 1
),
fav AS (
    SELECT DISTINCT ON (o.customer_key) o.customer_key, p.category AS favourite_category
    FROM core.fact_order_item i JOIN o USING (order_id) JOIN core.dim_product p USING (product_id)
    GROUP BY o.customer_key, p.category ORDER BY o.customer_key, sum(i.price) DESC
),
ret AS (SELECT customer_key, count(*) AS returns FROM core.fact_return GROUP BY 1),
web AS (
    SELECT customer_key, count(*) AS web_sessions, sum(pages_viewed) AS pages_viewed,
           count(*) FILTER (WHERE added_to_cart) AS cart_sessions
    FROM core.fact_web_session, s WHERE session_start_ts < s.snapshot_date GROUP BY 1
)
SELECT c.customer_key, c.city, c.state_code, r.region_name,
       min(o.purchase_ts)                               AS first_order_ts,
       max(o.purchase_ts)                               AS last_order_ts,
       (max(s.snapshot_date) - max(o.purchase_ts)::date) AS recency_days,
       (max(s.snapshot_date) - min(o.purchase_ts)::date) AS tenure_days,
       count(*)                                         AS orders,
       sum(o.items_count)                               AS items,
       round(sum(o.order_value), 2)                     AS monetary,
       round(avg(o.order_value), 2)                     AS avg_order_value,
       round(sum(o.gross_profit), 2)                    AS gross_profit,
       round(avg(o.review_score), 2)                    AS avg_review_score,
       min(o.review_score)                              AS min_review_score,
       round(avg(o.delivery_days), 1)                   AS avg_delivery_days,
       count(*) FILTER (WHERE o.is_late)                AS late_orders,
       round(avg(o.freight_value / nullif(o.order_value, 0)), 3) AS avg_freight_share,
       CASE WHEN count(*) > 1
            THEN round(((max(o.purchase_ts)::date - min(o.purchase_ts)::date)::numeric / (count(*) - 1)), 1)
       END                                              AS avg_days_between_orders,
       max(pay.main_payment_type)                       AS main_payment_type,
       max(pay.avg_installments)                        AS avg_installments,
       max(fav.favourite_category)                      AS favourite_category,
       coalesce(max(ret.returns), 0)                    AS returns,
       coalesce(max(web.web_sessions), 0)               AS web_sessions,
       coalesce(max(web.pages_viewed), 0)               AS pages_viewed,
       coalesce(max(web.cart_sessions), 0)              AS cart_sessions
FROM o
CROSS JOIN s
JOIN core.dim_customer c USING (customer_key)
JOIN core.dim_region r USING (state_code)
LEFT JOIN pay USING (customer_key)
LEFT JOIN fav USING (customer_key)
LEFT JOIN ret USING (customer_key)
LEFT JOIN web USING (customer_key)
GROUP BY c.customer_key, c.city, c.state_code, r.region_name;
CREATE UNIQUE INDEX ON analytics.customer_summary (customer_key);

-- RFM: Recency & Monetary in quintiles (5 = best).
-- Frequency cannot use quintiles because ~97% of customers have 1 order, so fixed bins:
--   1 order -> 1,  2 orders -> 3,  3 orders -> 4,  4+ orders -> 5
CREATE MATERIALIZED VIEW analytics.customer_rfm AS
WITH scored AS (
    SELECT customer_key, recency_days, orders AS frequency, monetary,
           6 - ntile(5) OVER (ORDER BY recency_days)  AS r_score,
           CASE WHEN orders >= 4 THEN 5 WHEN orders = 3 THEN 4 WHEN orders = 2 THEN 3 ELSE 1 END AS f_score,
           ntile(5) OVER (ORDER BY monetary)           AS m_score
    FROM analytics.customer_summary
)
SELECT *,
       r_score::text || f_score::text || m_score::text AS rfm_code,
       r_score + f_score + m_score                     AS rfm_total,
       CASE
           WHEN f_score >= 3 AND r_score >= 4 THEN 'Champions'
           WHEN f_score >= 3 AND r_score >= 2 THEN 'Loyal Customers'
           WHEN f_score >= 3                  THEN 'Can''t Lose Them'
           WHEN r_score = 5                   THEN 'New Customers'
           WHEN r_score = 4                   THEN 'Promising'
           WHEN r_score <= 2 AND m_score >= 4 THEN 'At Risk'
           WHEN r_score = 3                   THEN 'Need Attention'
           WHEN r_score = 2                   THEN 'Hibernating'
           ELSE                                    'Lost'
       END AS segment
FROM scored;
CREATE UNIQUE INDEX ON analytics.customer_rfm (customer_key);

CREATE VIEW analytics.segment_summary AS
SELECT segment,
       count(*) AS customers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS customers_pct,
       round(sum(monetary), 2) AS revenue,
       round(100 * sum(monetary) / sum(sum(monetary)) OVER (), 2) AS revenue_pct,
       round(avg(recency_days)) AS avg_recency_days,
       round(avg(frequency), 2) AS avg_orders,
       round(avg(monetary), 2) AS avg_monetary,
       CASE segment
           WHEN 'Champions'        THEN 'Reward: early access, loyalty perks, ask for reviews/referrals'
           WHEN 'Loyal Customers'  THEN 'Upsell higher-value categories, loyalty programme'
           WHEN 'Can''t Lose Them' THEN 'Win back now: personal offer, find out what went wrong'
           WHEN 'New Customers'    THEN 'Onboarding emails, second-purchase incentive'
           WHEN 'Promising'        THEN 'Recommend related products, limited-time offer'
           WHEN 'At Risk'          THEN 'High spenders going quiet: targeted discount, service check'
           WHEN 'Need Attention'   THEN 'Re-engage with personalised recommendations'
           WHEN 'Hibernating'      THEN 'Low-cost reactivation campaign'
           ELSE                         'Lost: only include in broad, cheap campaigns'
       END AS recommended_action
FROM analytics.customer_rfm GROUP BY segment;

-- Monthly cohort retention: % of each first-purchase cohort that ordered again N months later
CREATE MATERIALIZED VIEW analytics.cohort_retention AS
WITH o AS (
    SELECT customer_key, date_trunc('month', purchase_ts)::date AS order_month
    FROM core.fact_order WHERE is_completed AND in_analysis_period GROUP BY 1, 2
), c AS (
    SELECT customer_key, min(order_month) AS cohort_month FROM o GROUP BY 1
), a AS (
    SELECT c.cohort_month,
           (extract(year FROM age(o.order_month, c.cohort_month)) * 12
            + extract(month FROM age(o.order_month, c.cohort_month)))::int AS months_since_first,
           count(DISTINCT o.customer_key) AS active_customers
    FROM o JOIN c USING (customer_key) GROUP BY 1, 2
)
SELECT to_char(cohort_month, 'YYYY-MM') AS cohort, months_since_first, active_customers,
       first_value(active_customers) OVER (PARTITION BY cohort_month ORDER BY months_since_first) AS cohort_size,
       round(100.0 * active_customers
             / first_value(active_customers) OVER (PARTITION BY cohort_month ORDER BY months_since_first), 2)
           AS retention_pct
FROM a;

-- ================================================================ OPERATIONS
CREATE VIEW analytics.delivery_monthly AS
SELECT year_month, count(*) FILTER (WHERE delivered_customer_ts IS NOT NULL) AS delivered_orders,
       round(avg(delivery_days), 1) AS avg_delivery_days,
       round(100 * avg(is_late::int), 2) AS late_pct,
       round(avg(review_score) FILTER (WHERE is_late), 2)     AS avg_review_late,
       round(avg(review_score) FILTER (WHERE NOT is_late), 2) AS avg_review_on_time
FROM analytics.orders_completed GROUP BY 1;

CREATE VIEW analytics.review_monthly AS
SELECT o.year_month, count(*) AS reviews,
       round(avg(r.review_score), 2) AS avg_score,
       round(100 * avg((r.review_score >= 4)::int), 2) AS positive_pct,
       round(100 * avg((r.review_score <= 2)::int), 2) AS negative_pct,
       round(100 * avg(r.has_text::int), 2) AS with_text_pct
FROM core.fact_review r JOIN analytics.orders_completed o USING (order_id) GROUP BY 1;

CREATE VIEW analytics.payment_summary AS
SELECT p.payment_type, count(DISTINCT p.order_id) AS orders,
       round(sum(p.payment_value), 2) AS value,
       round(100 * sum(p.payment_value) / sum(sum(p.payment_value)) OVER (), 2) AS value_share_pct,
       round(avg(p.payment_value), 2) AS avg_payment,
       round(avg(p.installments), 2) AS avg_installments
FROM core.fact_payment p JOIN analytics.orders_completed o USING (order_id) GROUP BY 1;

CREATE VIEW analytics.returns_summary AS
SELECT r.reason, count(*) AS returns,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS share_pct,
       count(*) FILTER (WHERE r.status = 'refunded') AS refunded,
       round(sum(r.refund_amount), 2) AS refund_amount
FROM core.fact_return r GROUP BY 1;

CREATE VIEW analytics.web_funnel_monthly AS
SELECT to_char(session_date, 'YYYY-MM') AS year_month, channel, device,
       count(*) AS sessions,
       count(*) FILTER (WHERE added_to_cart) AS cart_sessions,
       count(converted_order_id) AS orders,
       round(100.0 * count(converted_order_id) / count(*), 2) AS conversion_pct
FROM core.fact_web_session
WHERE session_date BETWEEN '2017-01-01' AND '2018-08-31'
GROUP BY 1, 2, 3;

GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO cbi_readonly;
