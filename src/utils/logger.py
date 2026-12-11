import logging
import sys
from src.utils.config import Config


def get_logger(name: str) -> logging.Logger:
    """Returns a standardized logger writing to both console and logs/sentinel_etl.log."""
    logger = logging.getLogger(name)

    # Avoid adding duplicate handlers if get_logger is called multiple times
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 1. Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. File Handler
    Config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(Config.LOG_DIR / "sentinel_etl.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger
