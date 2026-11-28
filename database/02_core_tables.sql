-- =====================================================================
-- CORE STAR SCHEMA  (full refresh: dropped and recreated on every run)
-- Dimensions: dim_date, dim_region, dim_customer, dim_product, dim_seller
-- Facts:      fact_order (incl. delivery), fact_order_item, fact_payment,
--             fact_review, fact_return*, fact_web_session*
--             (* = generated data, Olist does not have it)
-- =====================================================================

DROP TABLE IF EXISTS core.fact_web_session, core.fact_return, core.fact_review,
    core.fact_payment, core.fact_order_item, core.fact_order,
    core.dim_seller, core.dim_product, core.dim_customer,
    core.dim_region, core.dim_date CASCADE;

-- ---------- DIMENSIONS ----------
CREATE TABLE core.dim_date (
    date_key        DATE PRIMARY KEY,
    year            SMALLINT NOT NULL,
    quarter         SMALLINT NOT NULL,
    month           SMALLINT NOT NULL,
    month_name      TEXT     NOT NULL,
    year_month      TEXT     NOT NULL,          -- '2018-03'
    week_of_year    SMALLINT NOT NULL,
    day_of_month    SMALLINT NOT NULL,
    day_of_week     SMALLINT NOT NULL,          -- 1=Mon .. 7=Sun
    day_name        TEXT     NOT NULL,
    is_weekend      BOOLEAN  NOT NULL,
    holiday_name    TEXT,                        -- Brazilian holidays + Black Friday
    is_holiday      BOOLEAN  NOT NULL
);

CREATE TABLE core.dim_region (
    state_code      CHAR(2) PRIMARY KEY,         -- 'SP'
    state_name      TEXT NOT NULL,               -- 'São Paulo'
    region_name     TEXT NOT NULL                -- 'Southeast'
);

CREATE TABLE core.dim_customer (
    customer_key        TEXT PRIMARY KEY,        -- Olist customer_unique_id (real person)
    zip_code_prefix     TEXT,
    city                TEXT,
    state_code          CHAR(2) REFERENCES core.dim_region(state_code),
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    first_order_ts      TIMESTAMP,
    last_order_ts       TIMESTAMP,
    total_orders        INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE core.dim_product (
    product_id              TEXT PRIMARY KEY,
    product_name            TEXT NOT NULL,       -- generated readable name
    category                TEXT NOT NULL,       -- English, 'unknown' if missing
    category_pt             TEXT,                -- original Portuguese
    weight_g                DOUBLE PRECISION,
    length_cm               DOUBLE PRECISION,
    height_cm               DOUBLE PRECISION,
    width_cm                DOUBLE PRECISION,
    photos_qty              SMALLINT,
    description_length      INTEGER,
    cost_ratio              NUMERIC(4,3) NOT NULL -- generated: unit cost = price * cost_ratio
);

CREATE TABLE core.dim_seller (
    seller_id           TEXT PRIMARY KEY,
    zip_code_prefix     TEXT,
    city                TEXT,
    state_code          CHAR(2) REFERENCES core.dim_region(state_code),
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION
);

-- ---------- FACTS ----------
CREATE TABLE core.fact_order (
    order_id                TEXT PRIMARY KEY,
    customer_key            TEXT NOT NULL REFERENCES core.dim_customer(customer_key),
    olist_customer_id       TEXT NOT NULL,       -- per-order id from Olist (kept for traceability)
    order_status            TEXT NOT NULL,
    is_completed            BOOLEAN NOT NULL,    -- false for canceled / unavailable
    purchase_ts             TIMESTAMP NOT NULL,
    purchase_date           DATE NOT NULL REFERENCES core.dim_date(date_key),
    approved_ts             TIMESTAMP,
    delivered_carrier_ts    TIMESTAMP,
    delivered_customer_ts   TIMESTAMP,
    estimated_delivery_date DATE,
    -- delivery metrics
    delivery_days           NUMERIC(6,2),        -- purchase -> customer delivery
    delay_days              NUMERIC(6,2),        -- delivered - estimated (positive = late)
    is_late                 BOOLEAN,
    -- money (BRL)
    items_count             INTEGER NOT NULL DEFAULT 0,
    items_value             NUMERIC(12,2) NOT NULL DEFAULT 0,
    freight_value           NUMERIC(12,2) NOT NULL DEFAULT 0,
    order_value             NUMERIC(12,2) NOT NULL DEFAULT 0,  -- items + freight
    payment_value           NUMERIC(12,2) NOT NULL DEFAULT 0,
    gross_profit            NUMERIC(12,2) NOT NULL DEFAULT 0,  -- items_value - cost
    -- review
    review_score            SMALLINT,            -- latest review for the order
    -- data quality
    in_analysis_period      BOOLEAN NOT NULL     -- 2017-01-01 .. 2018-08-31 (dense months)
);
CREATE INDEX ON core.fact_order (customer_key);
CREATE INDEX ON core.fact_order (purchase_date);

CREATE TABLE core.fact_order_item (
    order_id            TEXT NOT NULL REFERENCES core.fact_order(order_id),
    order_item_id       SMALLINT NOT NULL,
    product_id          TEXT NOT NULL REFERENCES core.dim_product(product_id),
    seller_id           TEXT NOT NULL REFERENCES core.dim_seller(seller_id),
    shipping_limit_ts   TIMESTAMP,
    price               NUMERIC(10,2) NOT NULL,
    freight_value       NUMERIC(10,2) NOT NULL,
    unit_cost           NUMERIC(10,2) NOT NULL,
    gross_profit        NUMERIC(10,2) NOT NULL,
    is_price_outlier    BOOLEAN NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);
CREATE INDEX ON core.fact_order_item (product_id);
CREATE INDEX ON core.fact_order_item (seller_id);

CREATE TABLE core.fact_payment (
    order_id            TEXT NOT NULL REFERENCES core.fact_order(order_id),
    payment_sequential  SMALLINT NOT NULL,
    payment_type        TEXT NOT NULL,
    installments        SMALLINT NOT NULL,
    payment_value       NUMERIC(10,2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE core.fact_review (
    review_id           TEXT NOT NULL,
    order_id            TEXT NOT NULL REFERENCES core.fact_order(order_id),
    review_score        SMALLINT NOT NULL CHECK (review_score BETWEEN 1 AND 5),
    comment_title       TEXT,
    comment_message     TEXT,
    has_text            BOOLEAN NOT NULL,
    created_ts          TIMESTAMP,
    answered_ts         TIMESTAMP,
    response_hours      NUMERIC(8,2),
    PRIMARY KEY (review_id, order_id)
);
CREATE INDEX ON core.fact_review (order_id);

CREATE TABLE core.fact_return (                -- GENERATED
    return_id           TEXT PRIMARY KEY,
    order_id            TEXT NOT NULL,
    order_item_id       SMALLINT NOT NULL,
    product_id          TEXT NOT NULL REFERENCES core.dim_product(product_id),
    customer_key        TEXT NOT NULL REFERENCES core.dim_customer(customer_key),
    return_ts           TIMESTAMP NOT NULL,
    reason              TEXT NOT NULL,
    status              TEXT NOT NULL,           -- refunded / rejected
    refund_amount       NUMERIC(10,2) NOT NULL,
    FOREIGN KEY (order_id, order_item_id) REFERENCES core.fact_order_item(order_id, order_item_id)
);

CREATE TABLE core.fact_web_session (           -- GENERATED
    session_id          TEXT PRIMARY KEY,
    customer_key        TEXT NOT NULL REFERENCES core.dim_customer(customer_key),
    session_start_ts    TIMESTAMP NOT NULL,
    session_date        DATE NOT NULL,
    device              TEXT NOT NULL,           -- mobile / desktop / tablet
    channel             TEXT NOT NULL,           -- organic / paid_search / social / email / direct
    pages_viewed        SMALLINT NOT NULL,
    products_viewed     SMALLINT NOT NULL,
    duration_seconds    INTEGER NOT NULL,
    added_to_cart       BOOLEAN NOT NULL,
    converted_order_id  TEXT                     -- order placed in this session, if any
);
CREATE INDEX ON core.fact_web_session (customer_key);
