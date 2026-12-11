from datetime import datetime, timezone
import uuid
from src.extract.json_extractor import extract_usgs_geojson
from src.extract.xml_extractor import extract_aws_status_xml
from src.load.oracle_loader import load_to_oracle
from src.transform.quality_gate import validate_and_transform
from src.utils.db import get_db_connection
from src.utils.logger import get_logger

logger = get_logger("sentinel_etl.main")


def run_pipeline() -> None:
    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    run_id = f"run_{started_at.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    logger.info(f"=== Starting Sentinel-ETL Pipeline | run_id={run_id} ===")

    try:
        # 1. Extract heterogeneous feeds + persist immutable raw snapshots
        json_records = extract_usgs_geojson(run_id)
        xml_records = extract_aws_status_xml(run_id)
        raw_records = json_records + xml_records
        total_extracted = len(raw_records)

        # 2. Transform, normalize & enforce data quality rules
        valid_df, quarantine_list = validate_and_transform(raw_records, run_id)

        # 3. Load Star Schema dimensions/facts, quarantine table & audit log
        load_to_oracle(
            valid_df=valid_df,
            quarantine_list=quarantine_list,
            run_id=run_id,
            started_at=started_at,
            total_extracted=total_extracted,
        )
        logger.info(f"=== Pipeline Completed Successfully | run_id={run_id} ===")

    except Exception as exc:
        finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        duration_ms = int(round((finished_at - started_at).total_seconds() * 1000))
        logger.critical(f"Pipeline aborted for run_id={run_id}: {exc}")
        try:
            with get_db_connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO etl_audit_log (
                        run_id, pipeline_name, started_at, finished_at, duration_ms,
                        status, rows_extracted, rows_valid, rows_quarantined, rows_upserted, error_message
                    ) VALUES (
                        ?, 'sentinel_etl_daily',
                        TO_TIMESTAMP(?, 'YYYY-MM-DD HH24:MI:SS'),
                        TO_TIMESTAMP(?, 'YYYY-MM-DD HH24:MI:SS'),
                        ?, 'FAILED', 0, 0, 0, 0, ?
                    )
                    """,
                    [
                        run_id,
                        started_at.strftime("%Y-%m-%d %H:%M:%S"),
                        finished_at.strftime("%Y-%m-%d %H:%M:%S"),
                        duration_ms,
                        str(exc)[:1000],
                    ],
                )
        except Exception as audit_err:
            logger.error(f"Could not write FAILED audit log entry: {audit_err}")
        raise


if __name__ == "__main__":
    run_pipeline()
