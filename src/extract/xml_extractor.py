from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET
from src.extract.http_client import fetch_with_retry
from src.utils.config import Config
from src.utils.logger import get_logger

logger = get_logger(__name__)
SOURCE_CODE = "AWS_STATUS_XML"


def extract_aws_status_xml(run_id: str) -> list[dict]:
    """
    1. Downloads raw RSS/XML feed from AWS Status.
    2. Persists immutable snapshot to data/raw/source=AWS_STATUS_XML/dt=YYYY-MM-DD/.
    3. Parses <item> elements into standardized raw event dictionaries.
    """
    raw_text = fetch_with_retry(Config.AWS_STATUS_XML_URL, SOURCE_CODE)
    root = ET.fromstring(raw_text)

    # Save immutable raw snapshot partitioned by source and UTC date
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    partition_dir: Path = Config.RAW_DATA_DIR / f"source={SOURCE_CODE}" / f"dt={date_str}"
    partition_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = partition_dir / f"{run_id}.xml"
    snapshot_path.write_text(raw_text, encoding="utf-8")
    logger.info(f"[{SOURCE_CODE}] Archived raw snapshot -> {snapshot_path}")

    records = []
    for item in root.findall("./channel/item"):
        guid_el = item.find("guid")
        title_el = item.find("title")
        pub_date_el = item.find("pubDate")
        item_xml_str = ET.tostring(item, encoding="unicode")

        records.append({
            "source_code": SOURCE_CODE,
            "raw_event_id": guid_el.text.strip() if guid_el is not None and guid_el.text else None,
            "event_title": title_el.text.strip() if title_el is not None and title_el.text else None,
            "event_category": "SERVICE_INCIDENT",
            "severity_value": 5.0,  # Baseline operational impact score for published incidents
            "place_raw": title_el.text.strip() if title_el is not None and title_el.text else "Global Cloud",
            "longitude": None,
            "latitude": None,
            "pub_date_raw": pub_date_el.text.strip() if pub_date_el is not None and pub_date_el.text else None,
            "raw_payload": item_xml_str,
        })

    logger.info(f"[{SOURCE_CODE}] Extracted {len(records)} raw XML records.")
    return records
