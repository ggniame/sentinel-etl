from datetime import datetime, timezone
import pandas as pd
from src.utils.db import get_db_connection
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _to_oracle_val(val):
    """Converts pandas NaN/NA values to Python None so JDBC binds them as SQL NULL."""
    if pd.isna(val):
        return None
    if hasattr(val, "item"):
        return val.item()
    return val


def load_to_oracle(
    valid_df: pd.DataFrame,
    quarantine_list: list[dict],
    run_id: str,
    started_at: datetime,
    total_extracted: int,
) -> int:
    """
    Loads dimensions, upserts facts via Oracle MERGE, inserts quarantined rows,
    and records execution telemetry in etl_audit_log within a single transaction.
    Returns count of fact rows upserted.
    """
    rows_upserted = 0

    with get_db_connection() as conn:
        cur = conn.cursor()

        # 1. Upsert DIM_REGION (deduplicated regions in batch)
        if not valid_df.empty:
            regions_df = valid_df[["region_code", "region_name", "latitude_band"]].drop_duplicates(
                subset=["region_code"]
            )
            region_merge_sql = """
                MERGE INTO dim_region tgt
                USING (SELECT ? AS region_code, ? AS region_name, ? AS latitude_band FROM dual) src
                ON (tgt.region_code = src.region_code)
                WHEN NOT MATCHED THEN
                    INSERT (region_code, region_name, latitude_band)
                    VALUES (src.region_code, src.region_name, src.latitude_band)
            """
            for _, r in regions_df.iterrows():
                cur.execute(
                    region_merge_sql,
                    [
                        _to_oracle_val(r["region_code"]),
                        _to_oracle_val(r["region_name"]),
                        _to_oracle_val(r["latitude_band"]),
                    ],
                )
            logger.info(f"Upserted {len(regions_df)} distinct regions into DIM_REGION.")

            # 2. Upsert DIM_DATE (deduplicated calendar dates in batch)
            dates_df = valid_df[
                [
                    "date_sk",
                    "full_date",
                    "year_num",
                    "quarter_num",
                    "month_num",
                    "month_name",
                    "day_of_week",
                    "day_name",
                    "is_weekend",
                ]
            ].drop_duplicates(subset=["date_sk"])

            date_merge_sql = """
                MERGE INTO dim_date tgt
                USING (
                    SELECT ? AS date_sk,
                           TO_DATE(?, 'YYYY-MM-DD') AS full_date,
                           ? AS year_num,
                           ? AS quarter_num,
                           ? AS month_num,
                           ? AS month_name,
                           ? AS day_of_week,
                           ? AS day_name,
                           ? AS is_weekend
                    FROM dual
                ) src
                ON (tgt.date_sk = src.date_sk)
                WHEN NOT MATCHED THEN
                    INSERT (
                        date_sk, full_date, year_num, quarter_num,
                        month_num, month_name, day_of_week, day_name, is_weekend
                    )
                    VALUES (
                        src.date_sk, src.full_date, src.year_num, src.quarter_num,
                        src.month_num, src.month_name, src.day_of_week, src.day_name, src.is_weekend
                    )
            """
            for _, d in dates_df.iterrows():
                cur.execute(
                    date_merge_sql,
                    [
                        _to_oracle_val(d["date_sk"]),
                        _to_oracle_val(d["full_date"]),
                        _to_oracle_val(d["year_num"]),
                        _to_oracle_val(d["quarter_num"]),
                        _to_oracle_val(d["month_num"]),
                        _to_oracle_val(d["month_name"]),
                        _to_oracle_val(d["day_of_week"]),
                        _to_oracle_val(d["day_name"]),
                        _to_oracle_val(d["is_weekend"]),
                    ],
                )
            logger.info(f"Upserted {len(dates_df)} distinct calendar dates into DIM_DATE.")

            # 3. Lookup Surrogate Keys for DIM_SOURCE and DIM_REGION
            cur.execute("SELECT source_code, source_sk FROM dim_source")
            source_map = {row[0]: row[1] for row in cur.fetchall()}

            cur.execute("SELECT region_code, region_sk FROM dim_region")
            region_map = {row[0]: row[1] for row in cur.fetchall()}

            # 4. Idempotent MERGE INTO FACT_TELEMETRY_EVENTS
            fact_merge_sql = """
                MERGE INTO fact_telemetry_events tgt
                USING (
                    SELECT ? AS event_natural_id,
                           ? AS source_sk,
                           ? AS region_sk,
                           ? AS date_sk,
                           ? AS event_title,
                           ? AS event_category,
                           ? AS severity_value,
                           ? AS severity_tier,
                           ? AS latitude,
                           ? AS longitude,
                           TO_TIMESTAMP(?, 'YYYY-MM-DD HH24:MI:SS') AS event_timestamp_utc,
                           ? AS run_id
                    FROM dual
                ) src
                ON (tgt.event_natural_id = src.event_natural_id)
                WHEN MATCHED THEN
                    UPDATE SET
                        tgt.region_sk = src.region_sk,
                        tgt.event_title = src.event_title,
                        tgt.severity_value = src.severity_value,
                        tgt.severity_tier = src.severity_tier,
                        tgt.run_id = src.run_id,
                        tgt.last_updated_utc = SYS_EXTRACT_UTC(SYSTIMESTAMP)
                WHEN NOT MATCHED THEN
                    INSERT (
                        event_natural_id, source_sk, region_sk, date_sk,
                        event_title, event_category, severity_value, severity_tier,
                        latitude, longitude, event_timestamp_utc, run_id
                    )
                    VALUES (
                        src.event_natural_id, src.source_sk, src.region_sk, src.date_sk,
                        src.event_title, src.event_category, src.severity_value, src.severity_tier,
                        src.latitude, src.longitude, src.event_timestamp_utc, src.run_id
                    )
            """
            for _, row in valid_df.iterrows():
                s_sk = source_map[row["source_code"]]
                r_sk = region_map[row["region_code"]]
                cur.execute(
                    fact_merge_sql,
                    [
                        _to_oracle_val(row["event_natural_id"]),
                        int(s_sk),
                        int(r_sk),
                        _to_oracle_val(row["date_sk"]),
                        _to_oracle_val(row["event_title"]),
                        _to_oracle_val(row["event_category"]),
                        _to_oracle_val(row["severity_value"]),
                        _to_oracle_val(row["severity_tier"]),
                        _to_oracle_val(row["latitude"]),
                        _to_oracle_val(row["longitude"]),
                        _to_oracle_val(row["event_timestamp_utc"]),
                        _to_oracle_val(row["run_id"]),
                    ],
                )
                rows_upserted += 1

            logger.info(f"Merged {rows_upserted} fact rows into FACT_TELEMETRY_EVENTS.")

        # 5. Insert Quarantined Records into QUARANTINE_EVENTS
        if quarantine_list:
            q_insert_sql = """
                INSERT INTO quarantine_events (
                    run_id, source_code, raw_event_id, rejection_rule, rejection_detail, raw_payload
                ) VALUES (?, ?, ?, ?, ?, ?)
            """
            for q in quarantine_list:
                cur.execute(
                    q_insert_sql,
                    [
                        q["run_id"],
                        q["source_code"],
                        q["raw_event_id"],
                        q["rejection_rule"],
                        q["rejection_detail"],
                        q["raw_payload"][:3900],
                    ],
                )
            logger.info(f"Logged {len(quarantine_list)} rejected records into QUARANTINE_EVENTS.")

        # 6. Write Execution Telemetry to ETL_AUDIT_LOG
        finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        duration_ms = int(round((finished_at - started_at).total_seconds() * 1000))
        status = "PARTIAL_SUCCESS" if quarantine_list else "SUCCESS"

        audit_sql = """
            INSERT INTO etl_audit_log (
                run_id, pipeline_name, started_at, finished_at, duration_ms,
                status, rows_extracted, rows_valid, rows_quarantined, rows_upserted
            ) VALUES (
                ?, 'sentinel_etl_daily',
                TO_TIMESTAMP(?, 'YYYY-MM-DD HH24:MI:SS'),
                TO_TIMESTAMP(?, 'YYYY-MM-DD HH24:MI:SS'),
                ?, ?, ?, ?, ?, ?
            )
        """
        cur.execute(
            audit_sql,
            [
                run_id,
                started_at.strftime("%Y-%m-%d %H:%M:%S"),
                finished_at.strftime("%Y-%m-%d %H:%M:%S"),
                duration_ms,
                status,
                total_extracted,
                len(valid_df),
                len(quarantine_list),
                rows_upserted,
            ],
        )
        logger.info(f"Recorded audit log for run_id={run_id} (status={status}, duration={duration_ms}ms).")

    return rows_upserted
