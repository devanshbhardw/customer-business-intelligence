-- =====================================================================
-- BUSINESS DETAILS for the admin listings (Customers / Products / Orders)
-- Re-created after every pipeline run (python -m pipeline.run_pipeline, step 8).
--
-- Olist is anonymised and has no inventory, so most of this is SYNTHETIC
-- (deterministic: derived from md5 of the ids, identical on every run):
--   * core.customer_profile   names, e-mail, phone            -> SYNTHETIC (fictitious people;
--                              e-mails use the reserved example.com domain, phones use 90000-xxxx)
--   * core.product_inventory  SKU (derived), stock levels      -> stock is SYNTHETIC
--   * core.order_financials   discount = REAL voucher payments; tax = ESTIMATED ICMS
-- =====================================================================

-- deterministic 0..1 "random" number from a text key
CREATE OR REPLACE FUNCTION core.det_rand(key TEXT) RETURNS DOUBLE PRECISION
LANGUAGE sql IMMUTABLE AS $$
    SELECT ('x' || substr(md5(key), 1, 8))::bit(32)::bigint / 4294967296.0
$$;

-- ------------------------------------------------------------ customers (synthetic identity)
DROP TABLE IF EXISTS core.customer_profile;
CREATE TABLE core.customer_profile AS
WITH names AS (
    SELECT ARRAY['Ana','Bruno','Camila','Daniel','Eduarda','Felipe','Gabriela','Henrique','Isabela','Joao',
                 'Juliana','Lucas','Larissa','Marcos','Mariana','Nicolas','Patricia','Pedro','Rafaela','Rodrigo',
                 'Sofia','Thiago','Vanessa','Vitor','Beatriz','Carlos','Fernanda','Gustavo','Leticia','Mateus',
                 'Amanda','Diego','Helena','Igor','Julia','Leonardo','Natalia','Otavio','Renata','Samuel'] AS first,
           ARRAY['Silva','Santos','Oliveira','Souza','Rodrigues','Ferreira','Alves','Pereira','Lima','Gomes',
                 'Costa','Ribeiro','Martins','Carvalho','Almeida','Lopes','Soares','Fernandes','Vieira','Barbosa',
                 'Rocha','Dias','Nascimento','Andrade','Moreira','Nunes','Marques','Machado','Mendes','Freitas'] AS last
), ddd AS (
    SELECT * FROM (VALUES ('SP','11'),('RJ','21'),('ES','27'),('MG','31'),('PR','41'),('SC','48'),('RS','51'),
                          ('DF','61'),('GO','62'),('TO','63'),('MT','65'),('MS','67'),('AC','68'),('RO','69'),
                          ('BA','71'),('SE','79'),('PE','81'),('AL','82'),('PB','83'),('RN','84'),('CE','85'),
                          ('PI','86'),('PA','91'),('AM','92'),('RR','95'),('AP','96'),('MA','98')) t(state_code, ddd)
)
SELECT c.customer_key,
       n.first[1 + floor(core.det_rand(c.customer_key || 'f') * 40)::int] AS first_name,
       n.last[1 + floor(core.det_rand(c.customer_key || 'l') * 30)::int]  AS last_name,
       NULL::TEXT AS full_name,
       NULL::TEXT AS email,
       '+55 (' || coalesce(d.ddd, '11') || ') 90000-' ||
           lpad((floor(core.det_rand(c.customer_key || 'p') * 10000))::int::text, 4, '0') AS phone
FROM core.dim_customer c CROSS JOIN names n LEFT JOIN ddd d ON d.state_code = c.state_code;

UPDATE core.customer_profile
SET full_name = first_name || ' ' || last_name,
    email = lower(first_name || '.' || last_name || '.' || left(customer_key, 6)) || '@example.com';
ALTER TABLE core.customer_profile ADD PRIMARY KEY (customer_key);
CREATE INDEX ON core.customer_profile (lower(full_name));
CREATE INDEX ON core.customer_profile (email);

-- ------------------------------------------------------------ products (SKU + synthetic stock)
DROP TABLE IF EXISTS core.product_inventory;
CREATE TABLE core.product_inventory AS
WITH sold AS (
    SELECT i.product_id, count(*) AS units_sold,
           count(*) FILTER (WHERE o.purchase_ts >= DATE '2018-08-22' - 90) AS units_last_90d,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY i.price) AS median_price,
           (array_agg(i.price ORDER BY o.purchase_ts DESC))[1] AS last_price,
           min(i.price) AS min_price, max(i.price) AS max_price,
           count(DISTINCT i.seller_id) AS sellers,
           min(o.purchase_ts)::date AS first_sold, max(o.purchase_ts)::date AS last_sold
    FROM core.fact_order_item i JOIN core.fact_order o USING (order_id)
    WHERE o.is_completed
    GROUP BY 1
)
SELECT p.product_id,
       upper(left(regexp_replace(coalesce(p.category, 'misc'), '[^a-z]', '', 'g'), 4)) || '-' || upper(left(p.product_id, 6)) AS sku,
       coalesce(s.units_sold, 0) AS units_sold,
       -- salable stock: ~2-12 weeks of recent demand, a few items out of stock (synthetic)
       CASE WHEN core.det_rand(p.product_id || 's0') < 0.08 THEN 0
            ELSE greatest(0, round(coalesce(s.units_last_90d, 0) / 13.0 * (2 + 10 * core.det_rand(p.product_id || 's1'))
                                   + 3 * core.det_rand(p.product_id || 's2')))::int
       END AS salable_qty,
       s.median_price, s.last_price, s.min_price, s.max_price, s.sellers, s.first_sold, s.last_sold
FROM core.dim_product p LEFT JOIN sold s USING (product_id);
ALTER TABLE core.product_inventory ADD COLUMN total_qty INTEGER;
UPDATE core.product_inventory SET total_qty = units_sold + salable_qty;   -- ever received = sold + still on hand
ALTER TABLE core.product_inventory ADD PRIMARY KEY (product_id);
CREATE UNIQUE INDEX ON core.product_inventory (sku, product_id);

-- ------------------------------------------------------------ orders (real discount, estimated tax)
DROP TABLE IF EXISTS core.order_financials;
CREATE TABLE core.order_financials AS
WITH pay AS (
    SELECT order_id,
           coalesce(sum(payment_value) FILTER (WHERE payment_type = 'voucher'), 0) AS voucher_value,
           sum(payment_value) AS paid
    FROM core.fact_payment GROUP BY 1
), seller_state AS (
    SELECT DISTINCT ON (i.order_id) i.order_id, s.state_code
    FROM core.fact_order_item i JOIN core.dim_seller s USING (seller_id)
    ORDER BY i.order_id, i.price DESC
)
SELECT o.order_id,
       o.items_value AS subtotal,
       o.freight_value AS freight,
       round(coalesce(p.voucher_value, 0), 2) AS discount,                   -- REAL: voucher payments
       -- ESTIMATED ICMS included in the price: 18% within a state, 12% between states
       CASE WHEN ss.state_code = c.state_code THEN 0.18 ELSE 0.12 END AS tax_rate,
       round(o.items_value * CASE WHEN ss.state_code = c.state_code THEN 0.18 ELSE 0.12 END, 2) AS tax_estimated,
       o.order_value AS total,
       round(coalesce(p.paid, 0), 2) AS paid
FROM core.fact_order o
JOIN core.dim_customer c USING (customer_key)
LEFT JOIN pay p USING (order_id)
LEFT JOIN seller_state ss USING (order_id);
ALTER TABLE core.order_financials ADD PRIMARY KEY (order_id);

CREATE INDEX IF NOT EXISTS fact_order_customer_idx ON core.fact_order (customer_key);
CREATE INDEX IF NOT EXISTS fact_order_item_product_idx ON core.fact_order_item (product_id);

GRANT SELECT ON core.customer_profile, core.product_inventory, core.order_financials TO cbi_readonly;
ANALYZE core.customer_profile;
ANALYZE core.product_inventory;
ANALYZE core.order_financials;
