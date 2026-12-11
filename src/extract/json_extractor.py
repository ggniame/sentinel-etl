import json
from datetime import datetime, timezone
from pathlib import Path
from src.extract.http_client import fetch_with_retry
from src.utils.config import Config
from src.utils.logger import get_logger

logger = get_logger(__name__)
SOURCE_CODE = "USGS_GEOJSON"


def extract_usgs_geojson(run_id: str) -> list[dict]:
    """
    1. Downloads raw GeoJSON payload from USGS.
    2. Persists immutable snapshot to data/raw/source=USGS_GEOJSON/dt=YYYY-MM-DD/.
    3. Parses features into standardized raw event dictionaries.
    """
    raw_text = fetch_with_retry(Config.USGS_GEOJSON_URL, SOURCE_CODE)
    payload = json.loads(raw_text)

    # Save immutable raw snapshot partitioned by source and UTC date
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    partition_dir: Path = Config.RAW_DATA_DIR / f"source={SOURCE_CODE}" / f"dt={date_str}"
    partition_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = partition_dir / f"{run_id}.json"
    snapshot_path.write_text(raw_text, encoding="utf-8")
    logger.info(f"[{SOURCE_CODE}] Archived raw snapshot -> {snapshot_path}")

    features = payload.get("features", [])
    records = []
    for feat in features:
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or [None, None, None]

        records.append({
            "source_code": SOURCE_CODE,
            "raw_event_id": feat.get("id"),
            "event_title": props.get("title"),
            "event_category": "SEISMIC",
            "severity_value": props.get("mag"),
            "place_raw": props.get("place"),
            "longitude": coords[0] if len(coords) > 0 else None,
            "latitude": coords[1] if len(coords) > 1 else None,
            "event_epoch_ms": props.get("time"),
            "raw_payload": json.dumps(feat),
        })

    logger.info(f"[{SOURCE_CODE}] Extracted {len(records)} raw JSON records.")
    return records
