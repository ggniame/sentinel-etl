-- Run this script connected as sentinel_user

--  DIMENSION TABLES

CREATE TABLE dim_source (
    source_sk       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_code     VARCHAR2(50)  NOT NULL UNIQUE, -- e.g., 'USGS_GEOJSON', 'STATUS_RSS_XML'
    source_name     VARCHAR2(150) NOT NULL,
    data_format     VARCHAR2(20)  NOT NULL,        -- 'JSON' or 'XML'
    endpoint_url    VARCHAR2(500) NOT NULL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE dim_region (
    region_sk       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    region_code     VARCHAR2(100) NOT NULL UNIQUE, -- Normalized region/zone key
    region_name     VARCHAR2(200) NOT NULL,
    latitude_band   VARCHAR2(30),                  -- e.g., 'Northern Mid-Latitude', 'Equatorial'
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE dim_date (
    date_sk         NUMBER(8)     PRIMARY KEY,     -- Smart key format: YYYYMMDD (e.g., 20261211)
    full_date       DATE          NOT NULL UNIQUE,
    year_num        NUMBER(4)     NOT NULL,
    quarter_num     NUMBER(1)     NOT NULL,
    month_num       NUMBER(2)     NOT NULL,
    month_name      VARCHAR2(15)  NOT NULL,
    day_of_week     NUMBER(1)     NOT NULL,
    day_name        VARCHAR2(15)  NOT NULL,
    is_weekend      CHAR(1)       CHECK (is_weekend IN ('Y', 'N')) NOT NULL
);

-- 2. FACT TABLE 

CREATE TABLE fact_telemetry_events (
    event_sk            NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_natural_id    VARCHAR2(150) NOT NULL UNIQUE, -- Deduplication / Idempotency key
    source_sk           NUMBER        NOT NULL REFERENCES dim_source(source_sk),
    region_sk           NUMBER        NOT NULL REFERENCES dim_region(region_sk),
    date_sk             NUMBER(8)     NOT NULL REFERENCES dim_date(date_sk),
    event_title         VARCHAR2(400) NOT NULL,
    event_category      VARCHAR2(100) NOT NULL,        -- e.g., 'SEISMIC', 'SERVICE_INCIDENT'
    severity_value      NUMBER(10, 4),                 -- Numeric metric (e.g., magnitude or impact score)
    severity_tier       VARCHAR2(20)  NOT NULL,        -- 'LOW', 'MODERATE', 'HIGH', 'CRITICAL'
    latitude            NUMBER(9, 6),
    longitude           NUMBER(9, 6),
    event_timestamp_utc TIMESTAMP     NOT NULL,
    last_updated_utc    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP NOT NULL,
    run_id              VARCHAR2(64)  NOT NULL         -- Lineage link to etl_audit_log
);

-- Indexes on Foreign Keys & Time Columns for fast analytical queries
CREATE INDEX idx_fact_source ON fact_telemetry_events(source_sk);
CREATE INDEX idx_fact_region ON fact_telemetry_events(region_sk);
CREATE INDEX idx_fact_date   ON fact_telemetry_events(date_sk);
CREATE INDEX idx_fact_ts     ON fact_telemetry_events(event_timestamp_utc);

-- 3. DATA QUALITY QUARANTINE TABLE (Fault Tolerance)

CREATE TABLE quarantine_events (
    quarantine_sk       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id              VARCHAR2(64)  NOT NULL,
    source_code         VARCHAR2(50)  NOT NULL,
    raw_event_id        VARCHAR2(200),
    rejection_rule      VARCHAR2(100) NOT NULL, -- e.g., 'NULL_NATURAL_ID', 'OUT_OF_RANGE_COORDS'
    rejection_detail    VARCHAR2(500) NOT NULL,
    raw_payload         CLOB          NOT NULL, -- Stores full JSON/XML snippet for replay
    quarantined_at      TIMESTAMP     DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE INDEX idx_quarantine_run ON quarantine_events(run_id);

-- 4. PIPELINE OBSERVABILITY & LINEAGE LOG

CREATE TABLE etl_audit_log (
    run_id              VARCHAR2(64)  PRIMARY KEY,
    pipeline_name       VARCHAR2(100) NOT NULL,
    started_at          TIMESTAMP     NOT NULL,
    finished_at         TIMESTAMP,
    duration_ms         NUMBER(12),
    status              VARCHAR2(20)  CHECK (status IN ('RUNNING', 'SUCCESS', 'PARTIAL_SUCCESS', 'FAILED')) NOT NULL,
    rows_extracted      NUMBER(10)    DEFAULT 0,
    rows_valid          NUMBER(10)    DEFAULT 0,
    rows_quarantined    NUMBER(10)    DEFAULT 0,
    rows_upserted       NUMBER(10)    DEFAULT 0,
    error_message       VARCHAR2(1000)
);

-- Seed initial data sources so dimension lookups work immediately
INSERT INTO dim_source (source_code, source_name, data_format, endpoint_url)
VALUES ('USGS_GEOJSON', 'USGS Global Seismic Telemetry Feed', 'JSON', 'https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson');

INSERT INTO dim_source (source_code, source_name, data_format, endpoint_url)
VALUES ('AWS_STATUS_XML', 'Cloud Service Health RSS/XML Feed', 'XML', 'https://status.aws.amazon.com/rss/all.rss');

COMMIT;
