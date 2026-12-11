import time
import requests
from src.utils.config import Config
from src.utils.logger import get_logger

logger = get_logger(__name__)


def fetch_with_retry(url: str, source_code: str) -> str:
    """
    Fetches raw text from an HTTP endpoint with exponential backoff retries.
    Raises RuntimeError if all attempts fail.
    """
    headers = {"User-Agent": "Sentinel-ETL/1.0 (DataEngineeringPortfolio)"}

    for attempt in range(1, Config.MAX_RETRIES + 1):
        try:
            logger.info(f"[{source_code}] Fetching URL (attempt {attempt}/{Config.MAX_RETRIES}): {url}")
            response = requests.get(url, headers=headers, timeout=Config.REQUEST_TIMEOUT_SEC)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            logger.warning(f"[{source_code}] Attempt {attempt} failed: {exc}")
            if attempt < Config.MAX_RETRIES:
                backoff_sec = 2 ** (attempt - 1)  # 1s, 2s, 4s
                time.sleep(backoff_sec)
            else:
                logger.error(f"[{source_code}] All {Config.MAX_RETRIES} fetch attempts failed.")
                raise RuntimeError(f"Extraction failed for {source_code} after {Config.MAX_RETRIES} attempts") from exc
