import pandas as pd
import streamlit as st
from src.utils.db import get_db_connection

st.set_page_config(page_title="Sentinel-ETL Monitor", layout="wide")
st.title("Sentinel-ETL Live Warehouse")

with get_db_connection() as conn:
    facts = pd.read_sql(
        """
        SELECT f.event_natural_id,
               s.source_code,
               r.region_name,
               f.event_title,
               f.severity_value,
               f.severity_tier,
               f.latitude,
               f.longitude,
               f.event_timestamp_utc
        FROM fact_telemetry_events f
        JOIN dim_source s ON f.source_sk = s.source_sk
        JOIN dim_region r ON f.region_sk = r.region_sk
        ORDER BY f.event_timestamp_utc DESC
        """,
        conn,
    )
    audit = pd.read_sql(
        """
        SELECT run_id, status, rows_extracted, rows_valid,
               rows_quarantined, rows_upserted, duration_ms, started_at
        FROM etl_audit_log
        ORDER BY started_at DESC
        """,
        conn,
    )
    quarantine = pd.read_sql(
        """
        SELECT run_id, source_code, raw_event_id,
               rejection_rule, rejection_detail, quarantined_at
        FROM quarantine_events
        ORDER BY quarantined_at DESC
        """,
        conn,
    )

# Sidebar filter
sources = ["All"] + sorted(facts["SOURCE_CODE"].dropna().unique().tolist())
chosen = st.sidebar.selectbox("Data Source", sources)
filtered = facts if chosen == "All" else facts[facts["SOURCE_CODE"] == chosen]

# Top summary cards
c1, c2, c3, c4 = st.columns(4)
c1.metric("Stored Events", len(filtered))
c2.metric("High / Critical", int(filtered["SEVERITY_TIER"].isin(["HIGH", "CRITICAL"]).sum()))
c3.metric("Pipeline Runs", len(audit))
c4.metric("Quarantined Rows", len(quarantine))

tab_overview, tab_map, tab_audit = st.tabs(["Events & Regions", "Earthquake Map", "Audit & Quarantine"])

with tab_overview:
    left, right = st.columns(2)
    with left:
        st.subheader("Top 10 Regions")
        st.bar_chart(filtered["REGION_NAME"].value_counts().head(10))
    with right:
        st.subheader("Events by Severity Tier")
        st.bar_chart(filtered["SEVERITY_TIER"].value_counts())

    st.subheader("Latest Events")
    st.dataframe(
        filtered[["SOURCE_CODE", "REGION_NAME", "SEVERITY_TIER", "SEVERITY_VALUE", "EVENT_TITLE", "EVENT_TIMESTAMP_UTC"]],
        width="stretch",
        hide_index=True,
    )

with tab_map:
    coords = filtered.dropna(subset=["LATITUDE", "LONGITUDE"]).rename(
        columns={"LATITUDE": "lat", "LONGITUDE": "lon"}
    )
    if coords.empty:
        st.info("No geographic coordinates for the selected source.")
    else:
        st.map(coords[["lat", "lon"]])

with tab_audit:
    st.subheader("Pipeline Run History (ETL_AUDIT_LOG)")
    st.dataframe(audit, width="stretch", hide_index=True)
    st.subheader("Rejected Records (QUARANTINE_EVENTS)")
    st.dataframe(quarantine, width="stretch", hide_index=True)
