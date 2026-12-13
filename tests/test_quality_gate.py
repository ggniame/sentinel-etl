from src.transform.normalizer import classify_severity, normalize_region
from src.transform.quality_gate import validate_and_transform


def test_classify_severity_tiers():
    assert classify_severity(None) == "LOW"
    assert classify_severity(1.8) == "LOW"
    assert classify_severity(3.2) == "MODERATE"
    assert classify_severity(5.0) == "HIGH"
    assert classify_severity(6.7) == "CRITICAL"


def test_normalize_region_parsing():
    code, name, band = normalize_region("14 km NW of Malibu, CA", 34.02)
    assert code == "CA"
    assert name == "CA"
    assert band == "Northern Mid-Latitude"

    cloud_code, cloud_name, cloud_band = normalize_region("Amazon EC2 (N. Virginia)", None)
    assert cloud_code == "N__VIRGINIA"
    assert cloud_name == "N. Virginia"
    assert cloud_band == "Cloud / Non-Terrestrial"


def test_quality_gate_isolates_invalid_and_deduplicates():
    sample_records = [
        # Valid record 1
        {
            "source_code": "USGS_GEOJSON",
            "raw_event_id": "evt_100",
            "event_title": "M 3.1 - 5 km S of Tokyo, Japan",
            "event_category": "SEISMIC",
            "severity_value": 3.1,
            "place_raw": "5 km S of Tokyo, Japan",
            "latitude": 35.68,
            "longitude": 139.76,
            "event_epoch_ms": 1733925600000,
        },
        # Duplicate natural key (should be deduplicated to prevent ORA-30926)
        {
            "source_code": "USGS_GEOJSON",
            "raw_event_id": "evt_100",
            "event_title": "M 3.2 - 5 km S of Tokyo, Japan",
            "event_category": "SEISMIC",
            "severity_value": 3.2,
            "place_raw": "5 km S of Tokyo, Japan",
            "latitude": 35.68,
            "longitude": 139.76,
            "event_epoch_ms": 1733925600000,
        },
        # Invalid latitude (> 90) -> must quarantine
        {
            "source_code": "USGS_GEOJSON",
            "raw_event_id": "evt_bad_lat",
            "event_title": "Corrupt Coordinate Event",
            "latitude": 145.0,
            "longitude": 10.0,
            "event_epoch_ms": 1733925600000,
        },
        # Missing natural ID -> must quarantine
        {
            "source_code": "AWS_STATUS_XML",
            "raw_event_id": None,
            "event_title": "Missing GUID Event",
            "pub_date_raw": "Fri, 11 Dec 2026 14:00:00 GMT",
        },
    ]

    valid_df, quarantine = validate_and_transform(sample_records, run_id="unit_test_run")

    assert len(valid_df) == 1
    assert valid_df.iloc[0]["severity_value"] == 3.2
    assert len(quarantine) == 2
    rules = {q["rejection_rule"] for q in quarantine}
    assert rules == {"OUT_OF_RANGE_LATITUDE", "NULL_NATURAL_ID"}
