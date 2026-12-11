import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve project root directory and load .env variables
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _get_required_env(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(f"Missing required environment variable: {key}. Check your .env file.")
    return value


class Config:
    # Oracle 19c Credentials
    ORACLE_USER: str = _get_required_env("ORACLE_USER")
    ORACLE_PASSWORD: str = _get_required_env("ORACLE_PASSWORD")
    ORACLE_DSN: str = _get_required_env("ORACLE_DSN")
    ORACLE_JDBC_JAR: str = _get_required_env("ORACLE_JDBC_JAR")

    # Storage Directories
    RAW_DATA_DIR: Path = BASE_DIR / os.getenv("RAW_DATA_DIR", "data/raw")
    QUARANTINE_DATA_DIR: Path = BASE_DIR / os.getenv("QUARANTINE_DATA_DIR", "data/quarantine")
    LOG_DIR: Path = BASE_DIR / "logs"

    # External Heterogeneous Feeds (JSON + XML)
    USGS_GEOJSON_URL: str = (
        "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    )
    AWS_STATUS_XML_URL: str = "https://status.aws.amazon.com/rss/all.rss"

    # HTTP Request Settings
    REQUEST_TIMEOUT_SEC: int = 15
    MAX_RETRIES: int = 3
