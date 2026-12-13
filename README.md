# Sentinel-ETL: Fault-Tolerant Heterogeneous Data Engineering Pipeline

**Sentinel-ETL** is an end-to-end, idempotent Data Engineering pipeline built with **Python, Pandas, and Oracle Database 19c**. It ingests live heterogeneous telemetry feeds (**USGS GeoJSON REST API** and **AWS Service Health XML/RSS**), persists immutable Hive-partitioned raw snapshots, enforces defensive data quality validation with quarantine isolation, and loads a normalized **Oracle 19c Star Schema** with full execution lineage.

---

## Architecture Overview

```text
+-----------------------+      +-----------------------+
|   USGS GeoJSON API    |      | AWS Status RSS (XML)  |
+-----------+-----------+      +-----------+-----------+
            |                              |
            +--------------+---------------+
                           v
          [ 1. Resilient Extract Layer ]
          - Exponential Backoff Retries (1s -> 2s -> 4s)
          - Immutable Hive-Partitioned Raw Staging:
            data/raw/source=<SRC>/dt=YYYY-MM-DD/<run_id>.<ext>
                           |
                           v
          [ 2. Transform & Data Quality Gate ]
          - Schema Harmonization & UTC Timestamp Parsing
          - Geographic & Cloud Region Normalization
          - In-Batch Deduplication (prevents Oracle ORA-30926)
                           |
             +-------------+-------------+
             | (Valid)                   | (Invalid)
             v                           v
[ 3. Oracle 19c Star Schema ]   [ 4. Quarantine & Observability ]
  - DIM_SOURCE / DIM_REGION       - QUARANTINE_EVENTS (Oracle + JSONL)
  - DIM_DATE                      - ETL_AUDIT_LOG (run telemetry & SLA)
  - FACT_TELEMETRY_EVENTS
    (Idempotent MERGE upserts)
```

---

## Key Engineering Decisions & Trade-Offs

* **Immutable Partitioned Raw Layer (`source=.../dt=...`):** Raw API responses are archived before parsing so transformations can be replayed or backfilled deterministically without re-querying external APIs.
* **Quarantine Routing vs. Pipeline Failure:** Malformed payloads (null natural keys, invalid timestamps, out-of-range coordinates) are isolated into `QUARANTINE_EVENTS` and `data/quarantine/` with exact rule diagnostics instead of crashing the batch.
* **Idempotent `MERGE INTO` Upserts:** Re-running the pipeline updates revised upstream events in place via natural business keys (`event_natural_id`) without generating duplicate fact rows.
* **In-Batch Deduplication Before `MERGE`:** Deduplicating business keys in Pandas prior to database execution prevents Oracle `ORA-30926` non-deterministic source row conflicts.
* **Transactional Context Management:** Database operations execute inside a Python context manager over Oracle 19c JDBC (`ojdbc8.jar`), committing atomically or rolling back on failure.

---

## Verified Execution Output

Running `python main.py` across multiple dates (`2026-12-11` and `2026-12-13`) demonstrates both idempotent `MERGE` behavior on repeated runs and multi-day fact accumulation (`488` total rows in `FACT_TELEMETRY_EVENTS` after the first `2026-12-13` run):

| Run ID | Status | Extracted | Valid | Quarantined | Duration (ms) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `run_20261211_150152_74bdd4` | `SUCCESS` | 287 | 287 | 0 | 3146 |
| `run_20261211_150158_b7a9af` | `SUCCESS` | 287 | 287 | 0 | 4119 |
| `run_20261213_135645_cee90c` | `SUCCESS` | 239 | 239 | 0 | 4899 |
| `run_20261213_140054_8481d2` | `SUCCESS` | 239 | 239 | 0 | 2756 |

---

## Project Structure

```text
sentinel-etl/
├── main.py                     # Pipeline orchestrator & failure audit handler
├── requirements.txt            # Python dependencies
├── .env.example                # Environment configuration template
├── sql/
│   ├── setup_user.sql          # Oracle 19c PDB user & tablespace quota setup
│   ├── create_schema.sql       # Star Schema, quarantine & audit DDL
│   └── analytics.sql           # Analytical SQL queries (CTEs & window functions)
├── src/
│   ├── extract/                # Retry HTTP client, JSON & XML extractors
│   ├── transform/              # Schema normalizer & quality gate
│   ├── load/                   # Oracle 19c dimensional & fact MERGE loader
│   └── utils/                  # Fail-fast config, logger & JDBC context manager
├── tests/
│   └── test_quality_gate.py    # Automated unit tests (pytest)
└── data/
    ├── raw/                    # Hive-partitioned raw snapshots (gitignored)
    └── quarantine/             # Rejected payload artifacts (gitignored)
```

---

## Quickstart

1. **Provision Oracle 19c Schema (`ORCLPDB`):**
   ```sql
   @sql/setup_user.sql
   CONN sentinel_user/"<password>"@localhost:1521/orclpdb
   @sql/create_schema.sql
   ```
2. **Configure Environment:**
   Copy `.env.example` to `.env` and set your Oracle credentials and `ORACLE_JDBC_JAR` path (e.g., `C:\app\oracle\product\19.3.0\dbhome_1\jdbc\lib\ojdbc8.jar`). Connectivity uses `JayDeBeApi` over JDBC rather than `python-oracledb` because Windows Application Control policies can block downloaded C-extension `.pyd` binaries.
3. **Install Dependencies & Run Tests:**
   ```bash
   pip install -r requirements.txt
   pytest -v
   ```
4. **Execute Pipeline:**
   ```bash
   python main.py
   ```
