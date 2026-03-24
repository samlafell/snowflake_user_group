"""
Spillage Monitor — Track query spillage across warehouses.

Reads from SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY and surfaces:
  • Summary KPIs (local / remote spillage, affected warehouses, worst offender)
  • Daily spillage trend (Plotly area chart)
  • Spillage breakdown by warehouse (Plotly horizontal bar)
  • Top spilling queries with severity indicators
  • Sizing recommendations for warehouses with significant spillage
"""

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

st.set_page_config(
    page_title="Spillage Monitor",
    page_icon=":material/water_drop:",
    layout="wide",
)

# ── Constants ────────────────────────────────────────────────────────────────

WAREHOUSE_SIZES = [
    "X-Small", "Small", "Medium", "Large", "X-Large",
    "2X-Large", "3X-Large", "4X-Large", "5X-Large", "6X-Large",
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def get_next_size(current_size: str) -> str | None:
    """Return the next warehouse size up, or None if already at max."""
    try:
        idx = WAREHOUSE_SIZES.index(current_size)
        return WAREHOUSE_SIZES[idx + 1] if idx < len(WAREHOUSE_SIZES) - 1 else None
    except ValueError:
        return None


def severity_label(row: pd.Series) -> str:
    if row["remote_spillage_gb"] > 0:
        return "🔴 High"
    if row["total_spillage_gb"] > 1:
        return "🟡 Medium"
    return "🟢 Low"


# ── Data Loading ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=600, show_spinner="Loading spillage data...")
def load_spillage_data(days: int) -> pd.DataFrame:
    conn = st.connection("snowflake")
    df = conn.query(
        f"""
        SELECT
            QUERY_ID,
            LEFT(QUERY_TEXT, 200)           AS QUERY_TEXT,
            WAREHOUSE_NAME,
            WAREHOUSE_SIZE,
            USER_NAME,
            START_TIME,
            TOTAL_ELAPSED_TIME / 1000       AS EXECUTION_TIME_SEC,
            BYTES_SPILLED_TO_LOCAL_STORAGE
                / POWER(1024, 3)            AS LOCAL_SPILLAGE_GB,
            BYTES_SPILLED_TO_REMOTE_STORAGE
                / POWER(1024, 3)            AS REMOTE_SPILLAGE_GB,
            (BYTES_SPILLED_TO_LOCAL_STORAGE
             + BYTES_SPILLED_TO_REMOTE_STORAGE)
                / POWER(1024, 3)            AS TOTAL_SPILLAGE_GB,
            BYTES_SCANNED / POWER(1024, 3)  AS DATA_SCANNED_GB
        FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
        WHERE START_TIME >= DATEADD(day, -{int(days)}, CURRENT_TIMESTAMP())
          AND (BYTES_SPILLED_TO_LOCAL_STORAGE > 0
               OR BYTES_SPILLED_TO_REMOTE_STORAGE > 0)
          AND WAREHOUSE_NAME IS NOT NULL
        ORDER BY TOTAL_SPILLAGE_GB DESC
        """,
    )
    df.columns = df.columns.str.lower()
    return df


# ── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.header(":material/tune: Filters")
    days_lookback = st.slider("Days Lookback", min_value=1, max_value=90, value=14)

data = load_spillage_data(days_lookback)

with st.sidebar:
    wh_options = (
        sorted(data["warehouse_name"].dropna().unique().tolist())
        if not data.empty
        else []
    )
    selected_warehouses = st.multiselect(
        "Warehouse",
        options=wh_options,
        default=[],
        placeholder="All warehouses",
    )

filtered = (
    data[data["warehouse_name"].isin(selected_warehouses)]
    if selected_warehouses
    else data
)

# ── Header ───────────────────────────────────────────────────────────────────

st.title(":material/water_drop: Spillage Monitor")
st.caption(f"Query spillage over the last **{days_lookback}** days")

if filtered.empty:
    st.info("No spillage detected for the selected filters.")
    st.stop()

# ── Summary Metrics ──────────────────────────────────────────────────────────

total_local = filtered["local_spillage_gb"].sum()
total_remote = filtered["remote_spillage_gb"].sum()
affected_wh = filtered["warehouse_name"].nunique()
worst_offender = (
    filtered.groupby("warehouse_name")["total_spillage_gb"].sum().idxmax()
)

with st.container(horizontal=True):
    st.metric("Local Spillage", f"{total_local:,.1f} GB", border=True)
    st.metric("Remote Spillage", f"{total_remote:,.1f} GB", border=True)
    st.metric("Affected Warehouses", affected_wh, border=True)
    st.metric("Worst Offender", worst_offender, border=True)

# ── Charts ───────────────────────────────────────────────────────────────────

col_trend, col_wh = st.columns(2)

# Daily spillage trend
with col_trend:
    with st.container(border=True):
        st.subheader("Daily Spillage Trend")
        daily = filtered.copy()
        daily["date"] = pd.to_datetime(daily["start_time"]).dt.date
        daily_agg = (
            daily.groupby("date")
            .agg(
                local_gb=("local_spillage_gb", "sum"),
                remote_gb=("remote_spillage_gb", "sum"),
            )
            .reset_index()
            .sort_values("date")
        )

        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=daily_agg["date"],
                y=daily_agg["local_gb"],
                name="Local",
                mode="lines",
                fill="tozeroy",
                line=dict(color="#636EFA"),
            )
        )
        fig_trend.add_trace(
            go.Scatter(
                x=daily_agg["date"],
                y=daily_agg["remote_gb"],
                name="Remote",
                mode="lines",
                fill="tozeroy",
                line=dict(color="#EF553B"),
            )
        )
        fig_trend.update_layout(
            yaxis_title="Spillage (GB)",
            legend=dict(orientation="h", yanchor="top", y=-0.15),
            margin=dict(l=0, r=0, t=10, b=0),
            height=380,
        )
        st.plotly_chart(fig_trend, use_container_width=True)

# Spillage by warehouse
with col_wh:
    with st.container(border=True):
        st.subheader("Spillage by Warehouse")
        wh_agg = (
            filtered.groupby("warehouse_name")
            .agg(
                local_gb=("local_spillage_gb", "sum"),
                remote_gb=("remote_spillage_gb", "sum"),
            )
            .reset_index()
            .sort_values("local_gb", ascending=True)
        )

        fig_wh = go.Figure()
        fig_wh.add_trace(
            go.Bar(
                y=wh_agg["warehouse_name"],
                x=wh_agg["local_gb"],
                name="Local",
                orientation="h",
                marker_color="#636EFA",
            )
        )
        fig_wh.add_trace(
            go.Bar(
                y=wh_agg["warehouse_name"],
                x=wh_agg["remote_gb"],
                name="Remote",
                orientation="h",
                marker_color="#EF553B",
            )
        )
        fig_wh.update_layout(
            barmode="stack",
            xaxis_title="Spillage (GB)",
            legend=dict(orientation="h", yanchor="top", y=-0.15),
            margin=dict(l=0, r=0, t=10, b=0),
            height=380,
        )
        st.plotly_chart(fig_wh, use_container_width=True)

# ── Top Spilling Queries ─────────────────────────────────────────────────────

with st.container(border=True):
    st.subheader("Top Spilling Queries")

    top_queries = filtered.head(100).copy()
    top_queries["severity"] = top_queries.apply(severity_label, axis=1)

    st.dataframe(
        top_queries[
            [
                "severity",
                "warehouse_name",
                "total_spillage_gb",
                "local_spillage_gb",
                "remote_spillage_gb",
                "execution_time_sec",
                "data_scanned_gb",
                "user_name",
                "query_text",
            ]
        ],
        column_config={
            "severity": "Severity",
            "warehouse_name": "Warehouse",
            "total_spillage_gb": st.column_config.NumberColumn(
                "Total (GB)", format="%.2f"
            ),
            "local_spillage_gb": st.column_config.NumberColumn(
                "Local (GB)", format="%.2f"
            ),
            "remote_spillage_gb": st.column_config.NumberColumn(
                "Remote (GB)", format="%.2f"
            ),
            "execution_time_sec": st.column_config.NumberColumn(
                "Duration (s)", format="%.1f"
            ),
            "data_scanned_gb": st.column_config.NumberColumn(
                "Scanned (GB)", format="%.2f"
            ),
            "user_name": "User",
            "query_text": st.column_config.TextColumn("Query", width="large"),
        },
        hide_index=True,
        use_container_width=True,
        height=400,
    )

# ── Sizing Recommendations ───────────────────────────────────────────────────

with st.container(border=True):
    st.subheader("Sizing Recommendations")

    wh_stats = (
        filtered.groupby(["warehouse_name", "warehouse_size"])
        .agg(
            total_spillage_gb=("total_spillage_gb", "sum"),
            remote_spillage_gb=("remote_spillage_gb", "sum"),
            query_count=("query_id", "count"),
            avg_spillage_gb=("total_spillage_gb", "mean"),
        )
        .reset_index()
        .sort_values("total_spillage_gb", ascending=False)
    )

    # Only show warehouses with meaningful spillage (>100 MB)
    wh_stats = wh_stats[wh_stats["total_spillage_gb"] > 0.1]

    if wh_stats.empty:
        st.info("No warehouses with significant spillage requiring resize recommendations.")
    else:
        for _, row in wh_stats.iterrows():
            current = row["warehouse_size"]
            next_size = get_next_size(current) if pd.notna(current) else None
            has_remote = row["remote_spillage_gb"] > 0
            icon = "🔴" if has_remote else "🟡"

            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([2, 1, 1, 3])
                c1.markdown(f"**{row['warehouse_name']}**")
                c2.metric("Current Size", current or "Unknown")
                c3.metric("Spilling Queries", int(row["query_count"]))

                if next_size:
                    reason = (
                        "Remote spillage detected — strongly consider upsizing"
                        if has_remote
                        else "Significant local spillage — upsizing may help"
                    )
                    c4.markdown(
                        f"{icon} **Recommend: {next_size}**  \n"
                        f"{reason}  \n"
                        f"Total: {row['total_spillage_gb']:.1f} GB across "
                        f"{int(row['query_count'])} queries"
                    )
                elif current and current == WAREHOUSE_SIZES[-1]:
                    c4.markdown(
                        f"{icon} **Already at max size**  \n"
                        "Consider query optimization, clustering keys, "
                        "or reducing data scanned."
                    )
                else:
                    c4.markdown(
                        f"{icon} **Review query patterns**  \n"
                        "Warehouse size unknown — check if queries can be optimized."
                    )
