from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from typing import Optional


def parse_to_utc(record: dict) -> Optional[datetime]:
    """Converts epoch milliseconds (JSON) or RFC-2822 strings (XML) into timezone-naive UTC datetime."""
    try:
        if record.get("event_epoch_ms") is not None:
            epoch_sec = float(record["event_epoch_ms"]) / 1000.0
            return datetime.fromtimestamp(epoch_sec, tz=timezone.utc).replace(tzinfo=None)

        if record.get("pub_date_raw"):
            dt = parsedate_to_datetime(record["pub_date_raw"])
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, TypeError, OverflowError):
        return None
    return None


def classify_severity(value: Optional[float]) -> str:
    """Maps numeric severity/magnitude onto standardized operational tiers."""
    if value is None:
        return "LOW"
    if value >= 6.0:
        return "CRITICAL"
    if value >= 4.5:
        return "HIGH"
    if value >= 2.5:
        return "MODERATE"
    return "LOW"


def normalize_region(place_raw: Optional[str], latitude: Optional[float]) -> tuple[str, str, str]:
    """
    Standardizes raw location strings into (region_code, region_name, latitude_band).
    Example: '14 km NW of Malibu, CA' -> ('CA', 'CA', 'Northern Mid-Latitude')
    """
    # Determine latitude band
    if latitude is None:
        lat_band = "Cloud / Non-Terrestrial"
    elif latitude > 23.5:
        lat_band = "Northern Mid-Latitude"
    elif latitude >= -23.5:
        lat_band = "Tropical / Equatorial"
    else:
        lat_band = "Southern Mid-Latitude"

    if not place_raw or not str(place_raw).strip():
        return ("UNKNOWN", "Unknown Region", lat_band)

    cleaned = str(place_raw).strip()

    # Strip leading distance offsets like "14 km NW of "
    cleaned = re.sub(r"^\d+(\.\d+)?\s*km\s+[NSEW]{1,3}\s+of\s+", "", cleaned, flags=re.IGNORECASE)

    # Extract trailing state/country segment after comma if present (e.g., "Malibu, CA" -> "CA")
    if "," in cleaned:
        region_name = cleaned.split(",")[-1].strip()
    elif "(" in cleaned and ")" in cleaned:
        # Extract cloud region from titles like "Amazon EC2 (N. Virginia)"
        region_name = cleaned.split("(")[-1].split(")")[0].strip()
    else:
        region_name = cleaned[:80]

    region_code = re.sub(r"[^A-Z0-9_]", "_", region_name.upper()).strip("_")[:50] or "UNKNOWN"
    return (region_code, region_name[:200], lat_band)
