-- Sentinel-ETL: Analytical Warehouse & Data Governance Queries (Oracle 19c)

--  Executive Summary by Data Source & Severity Tier
SELECT
    s.source_code,
    s.data_format,
    f.severity_tier,
    COUNT(*) AS event_count,
    ROUND(AVG(f.severity_value), 2) AS avg_severity,
    MAX(f.severity_value) AS max_severity
FROM fact_telemetry_events f
JOIN dim_source s ON f.source_sk = s.source_sk
GROUP BY s.source_code, s.data_format, f.severity_tier
ORDER BY s.source_code, event_count DESC;

--  Top 3 Most Active Regions per Source 
WITH regional_counts AS (
    SELECT
        s.source_code,
        r.region_name,
        r.latitude_band,
        COUNT(*) AS total_events,
        ROUND(MAX(f.severity_value), 2) AS peak_severity,
        DENSE_RANK() OVER (
            PARTITION BY s.source_code
            ORDER BY COUNT(*) DESC, MAX(f.severity_value) DESC
        ) AS region_rank
    FROM fact_telemetry_events f
    JOIN dim_source s ON f.source_sk = s.source_sk
    JOIN dim_region r ON f.region_sk = r.region_sk
    GROUP BY s.source_code, r.region_name, r.latitude_band
)
SELECT
    source_code,
    region_rank,
    region_name,
    latitude_band,
    total_events,
    peak_severity
FROM regional_counts
WHERE region_rank <= 3
ORDER BY source_code, region_rank;

--  Weekday vs. Weekend Telemetry Distribution
SELECT
    d.is_weekend,
    d.day_name,
    COUNT(*) AS event_volume,
    SUM(CASE WHEN f.severity_tier IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END) AS high_impact_events
FROM fact_telemetry_events f
JOIN dim_date d ON f.date_sk = d.date_sk
GROUP BY d.is_weekend, d.day_name, d.day_of_week
ORDER BY d.day_of_week;

--  Pipeline SLA & Data Quality Audit Report (Observability)
SELECT
    run_id,
    status,
    rows_extracted,
    rows_valid,
    rows_quarantined,
    ROUND((rows_valid / NULLIF(rows_extracted, 0)) * 100, 2) AS quality_pass_rate_pct,
    duration_ms,
    TO_CHAR(started_at, 'YYYY-MM-DD HH24:MI:SS') AS started_utc
FROM etl_audit_log
ORDER BY started_at DESC;
