from contextlib import contextmanager
import jaydebeapi
from src.utils.config import Config
from src.utils.logger import get_logger

logger = get_logger(__name__)


@contextmanager
def get_db_connection():
    """
    Context manager providing an Oracle 19c JDBC connection via ojdbc8.jar.
    Commits automatically on clean exit; rolls back on any exception.
    """
    conn = None
    jdbc_url = f"jdbc:oracle:thin:@//{Config.ORACLE_DSN}"
    try:
        conn = jaydebeapi.connect(
            "oracle.jdbc.driver.OracleDriver",
            jdbc_url,
            [Config.ORACLE_USER, Config.ORACLE_PASSWORD],
            Config.ORACLE_JDBC_JAR,
        )
        conn.jconn.setAutoCommit(False)
        yield conn
        conn.commit()
    except Exception as exc:
        if conn:
            conn.rollback()
        logger.error(f"Oracle JDBC transaction failed — rolled back: {exc}")
        raise
    finally:
        if conn:
            conn.close()
