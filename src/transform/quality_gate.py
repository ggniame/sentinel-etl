import json
from datetime import datetime, timezone
import pandas as pd
from src.transform.normalizer import classify_severity, normalize_region, parse_to_utc
from src.utils.config import Config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def validate_and_transform(raw_records: list[dict], run_id: str) -> tuple[pd.DataFrame, list[dict]]:
    """
    Validates raw extracted records against Data Quality rules.
    Returns:
      - valid_df: Deduplicated, normalized DataFrame ready for Oracle Star Schema load.
      - quarantine_list: Rejected records with exact rule codes for database & file logging.
    """
    valid_rows = []
    quarantine_list = []

    for rec in raw_records:
        source_code = rec.get("source_code", "UNKNOWN")
        raw_id = rec.get("raw_event_id")
        raw_payload = rec.get("raw_payload", "{}")

        def reject(rule: str, detail: str):
            quarantine_list.append({
                "run_id": run_id,
                "source_code": source_code,
                "raw_event_id": str(raw_id)[:200] if raw_id else None,
                "rejection_rule": rule,
                "rejection_detail": detail[:500],
                "raw_payload": raw_payload,
            })

        # Rule 1: Natural Business Key must exist
        if not raw_id or not str(raw_id).strip():
            reject("NULL_NATURAL_ID", "Missing raw_event_id required for idempotent upsert.")
            continue

        # Rule 2: Event title must exist
        title = rec.get("event_title")
        if not title or not str(title).strip():
            reject("NULL_EVENT_TITLE", "Missing event_title field.")
            continue

        # Rule 3: Timestamp must parse cleanly to UTC
        event_ts = parse_to_utc(rec)
        if event_ts is None:
            reject("INVALID_TIMESTAMP", "Could not parse event timestamp into UTC.")
            continue

        # Rule 4: Geographic coordinates (if present) must fall within physical bounds
        lat = rec.get("latitude")
        lon = rec.get("longitude")
        if lat is not None and not (-90.0 <= float(lat) <= 90.0):
            reject("OUT_OF_RANGE_LATITUDE", f"Latitude {lat} outside [-90, 90].")
            continue
        if lon is not None and not (-180.0 <= float(lon) <= 180.0):
            reject("OUT_OF_RANGE_LONGITUDE", f"Longitude {lon} outside [-180, 180].")
            continue

        # Rule 5: Numeric severity cannot be corrupted below -5.0
        sev_val = rec.get("severity_value")
        if sev_val is not None:
            try:
                sev_val = float(sev_val)
                if sev_val < -5.0:
                    reject("CORRUPTED_SEVERITY", f"Severity {sev_val} below minimum threshold -5.0.")
                    continue
            except (ValueError, TypeError):
                reject("NON_NUMERIC_SEVERITY", f"Severity '{sev_val}' is not numeric.")
                continue

        # Passed all checks -> Normalize & Enrich
        region_code, region_name, lat_band = normalize_region(rec.get("place_raw"), lat)
        natural_id = f"{source_code}:{str(raw_id).strip()}"[:150]

        valid_rows.append({
            "event_natural_id": natural_id,
            "source_code": source_code,
            "region_code": region_code,
            "region_name": region_name,
            "latitude_band": lat_band,
            "date_sk": int(event_ts.strftime("%Y%m%d")),
            "full_date": event_ts.strftime("%Y-%m-%d"),
            "year_num": event_ts.year,
            "quarter_num": (event_ts.month - 1) // 3 + 1,
            "month_num": event_ts.month,
            "month_name": event_ts.strftime("%B"),
            "day_of_week": event_ts.isoweekday(),
            "day_name": event_ts.strftime("%A"),
            "is_weekend": "Y" if event_ts.isoweekday() in (6, 7) else "N",
            "event_title": str(title).strip()[:400],
            "event_category": rec.get("event_category", "GENERAL"),
            "severity_value": sev_val,
            "severity_tier": classify_severity(sev_val),
            "latitude": float(lat) if lat is not None else None,
            "longitude": float(lon) if lon is not None else None,
            "event_timestamp_utc": event_ts.strftime("%Y-%m-%d %H:%M:%S"),
            "run_id": run_id,
        })

    # Convert valid rows to DataFrame and deduplicate on natural key (prevents Oracle ORA-30926)
    valid_df = pd.DataFrame(valid_rows)
    if not valid_df.empty:
        before_dedup = len(valid_df)
        valid_df = valid_df.drop_duplicates(subset=["event_natural_id"], keep="last").reset_index(drop=True)
        dups_removed = before_dedup - len(valid_df)
        if dups_removed > 0:
            logger.info(f"Removed {dups_removed} duplicate natural keys inside batch.")

    # Persist local JSONL quarantine artifact if any records failed validation
    if quarantine_list:
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        q_dir = Config.QUARANTINE_DATA_DIR / f"dt={date_str}"
        q_dir.mkdir(parents=True, exist_ok=True)
        q_path = q_dir / f"{run_id}_quarantine.jsonl"
        with q_path.open("w", encoding="utf-8") as f:
            for item in quarantine_list:
                f.write(json.dumps(item) + "\n")
        logger.warning(f"Quarantined {len(quarantine_list)} invalid records -> {q_path}")

    logger.info(f"Quality Gate complete: {len(valid_df)} valid | {len(quarantine_list)} quarantined.")
    return valid_df, quarantine_list
