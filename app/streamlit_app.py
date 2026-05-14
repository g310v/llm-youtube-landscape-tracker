from supabase import create_client
import json
import os
import sqlite3
from typing import Any

import pandas as pd
import streamlit as st
from dotenv import load_dotenv


load_dotenv()

DATABASE_PATH = os.getenv("DATABASE_PATH", "llm_youtube_tracker.sqlite3")

APP_DATA_SOURCE = os.getenv("APP_DATA_SOURCE", "sqlite").lower()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_READ_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")


st.set_page_config(
    page_title="LLM YouTube Landscape Tracker",
    layout="wide",
)


def parse_json_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    if not isinstance(value, str) or not value.strip():
        return []

    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def compact_list(value: Any) -> str:
    items = parse_json_list(value)
    if not items:
        return ""

    if all(isinstance(item, str) for item in items):
        return ", ".join(items)

    return json.dumps(items, ensure_ascii=False)


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce")
    df["date"] = df["published_at"].dt.date

    df["transcript_available"] = df["transcript_available"].fillna(0).astype(int)
    df["has_summary"] = df["summary"].notna() & (df["summary"].astype(str).str.len() > 0)

    df["primary_topics_display"] = df["primary_topics"].apply(compact_list)
    df["models_display"] = df["models_mentioned"].apply(compact_list)
    df["companies_display"] = df["companies_mentioned"].apply(compact_list)
    df["claims_display"] = df["main_claims"].apply(compact_list)

    return df


def load_data_from_sqlite() -> pd.DataFrame:
    if not os.path.exists(DATABASE_PATH):
        return pd.DataFrame()

    conn = sqlite3.connect(DATABASE_PATH)

    query = """
    SELECT
        v.video_id,
        v.published_at,
        v.channel_name,
        v.title,
        v.url,
        t.transcript_available,
        t.transcript_source,
        t.language,
        LENGTH(t.transcript_text) AS transcript_chars,
        s.speaker,
        s.primary_topics,
        s.secondary_topics,
        s.models_mentioned,
        s.companies_mentioned,
        s.main_claims,
        s.summary,
        s.stance,
        s.audience_type,
        s.technical_depth,
        s.evidence_quotes,
        s.relation_to_other_channels,
        s.confidence_score
    FROM videos v
    LEFT JOIN transcripts t
        ON v.video_id = t.video_id
    LEFT JOIN summaries s
        ON v.video_id = s.video_id
    ORDER BY v.published_at DESC
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    return normalize_dataframe(df)


def load_data_from_supabase() -> pd.DataFrame:
    if not SUPABASE_URL or not SUPABASE_KEY:
        st.error("Supabase credentials are missing. Check SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY.")
        return pd.DataFrame()

    client = create_client(SUPABASE_URL, SUPABASE_KEY)

    response = (
        client.table("dashboard_videos")
        .select("*")
        .order("published_at", desc=True)
        .execute()
    )

    data = response.data or []

    df = pd.DataFrame(data)

    return normalize_dataframe(df)


def load_data() -> pd.DataFrame:
    if APP_DATA_SOURCE == "supabase":
        return load_data_from_supabase()

    return load_data_from_sqlite()


def build_topic_counts(df: pd.DataFrame) -> pd.DataFrame:
    topic_rows = []

    for _, row in df.iterrows():
        topics = parse_json_list(row.get("primary_topics"))
        for topic in topics:
            topic_rows.append(
                {
                    "topic": topic,
                    "channel_name": row.get("channel_name"),
                    "video_id": row.get("video_id"),
                }
            )

    if not topic_rows:
        return pd.DataFrame(columns=["topic", "count"])

    topic_df = pd.DataFrame(topic_rows)

    return (
        topic_df.groupby("topic")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )


def show_video_card(row: pd.Series) -> None:
    title = row.get("title", "Untitled")
    url = row.get("url", "")
    channel = row.get("channel_name", "Unknown channel")
    date = row.get("date", "")
    transcript_available = row.get("transcript_available", 0)
    transcript_source = row.get("transcript_source", "")
    transcript_chars = row.get("transcript_chars", 0)
    summary = row.get("summary", "")
    confidence = row.get("confidence_score", None)

    with st.container(border=True):
        st.markdown(f"### [{title}]({url})")
        st.caption(f"{channel} • {date}")

        c1, c2, c3, c4 = st.columns(4)

        with c1:
            st.metric("Transcript", "Available" if transcript_available == 1 else "Unavailable")

        with c2:
            st.metric("Transcript chars", int(transcript_chars) if pd.notna(transcript_chars) else 0)

        with c3:
            st.metric("Stance", row.get("stance") or "—")

        with c4:
            if pd.notna(confidence):
                st.metric("Confidence", f"{float(confidence):.2f}")
            else:
                st.metric("Confidence", "—")

        st.markdown("**Primary topics:**")
        st.write(row.get("primary_topics_display") or "Not summarized yet")

        st.markdown("**Models mentioned:**")
        st.write(row.get("models_display") or "None detected")

        st.markdown("**Companies mentioned:**")
        st.write(row.get("companies_display") or "None detected")

        st.markdown("**Summary:**")
        st.write(summary if summary else "No summary yet.")

        with st.expander("Main claims"):
            claims = parse_json_list(row.get("main_claims"))

            if claims:
                for claim in claims:
                    st.write(f"- {claim}")
            else:
                st.write("No claims extracted yet.")

        with st.expander("Transcript evidence"):
            evidence = parse_json_list(row.get("evidence_quotes"))

            if evidence:
                for item in evidence:
                    if isinstance(item, dict):
                        quote = item.get("quote", "")
                        supports = item.get("supports", "")
                        st.markdown(f"> {quote}")
                        if supports:
                            st.caption(f"Supports: {supports}")
                    else:
                        st.write(item)
            else:
                st.write("No evidence quotes available.")

        with st.expander("Relation to other channels"):
            st.write(row.get("relation_to_other_channels") or "No relation analysis yet.")


st.title("LLM YouTube Landscape Tracker")
st.caption(
    "A transcript-grounded tracker for popular YouTube channels covering large language models."
)

df = load_data()

if df.empty:
    st.warning("No database rows found yet. Run the pipeline first.")
    st.stop()


# Sidebar filters
st.sidebar.header("Filters")

channel_options = sorted(df["channel_name"].dropna().unique().tolist())
selected_channels = st.sidebar.multiselect(
    "Channels",
    options=channel_options,
    default=channel_options,
)

transcript_filter = st.sidebar.selectbox(
    "Transcript status",
    options=["All", "Available only", "Unavailable only"],
)

summary_filter = st.sidebar.selectbox(
    "Summary status",
    options=["All", "Summarized only", "Not summarized only"],
)

stance_options = sorted(df["stance"].dropna().unique().tolist())
selected_stances = st.sidebar.multiselect(
    "Stance",
    options=stance_options,
    default=stance_options,
)

search_text = st.sidebar.text_input("Search title / summary / claims")


filtered = df.copy()

if selected_channels:
    filtered = filtered[filtered["channel_name"].isin(selected_channels)]

if transcript_filter == "Available only":
    filtered = filtered[filtered["transcript_available"] == 1]
elif transcript_filter == "Unavailable only":
    filtered = filtered[filtered["transcript_available"] == 0]

if summary_filter == "Summarized only":
    filtered = filtered[filtered["has_summary"]]
elif summary_filter == "Not summarized only":
    filtered = filtered[~filtered["has_summary"]]

if selected_stances:
    filtered = filtered[
        filtered["stance"].isin(selected_stances) | filtered["stance"].isna()
    ]

if search_text.strip():
    query = search_text.lower().strip()
    filtered = filtered[
        filtered["title"].fillna("").str.lower().str.contains(query)
        | filtered["summary"].fillna("").str.lower().str.contains(query)
        | filtered["claims_display"].fillna("").str.lower().str.contains(query)
    ]


# Metrics
total_videos = len(df)
total_channels = df["channel_name"].nunique()
transcript_available = int(df["transcript_available"].sum())
summary_count = int(df["has_summary"].sum())

m1, m2, m3, m4 = st.columns(4)

m1.metric("Videos tracked", total_videos)
m2.metric("Channels tracked", total_channels)
m3.metric("Transcript-backed videos", transcript_available)
m4.metric("Summarized videos", summary_count)


tab_overview, tab_explorer, tab_raw = st.tabs(
    ["Landscape Overview", "Video Explorer", "Raw Table"]
)


with tab_overview:
    st.subheader("Transcript Coverage by Channel")

    coverage = (
        df.groupby("channel_name")
        .agg(
            videos=("video_id", "count"),
            transcript_backed=("transcript_available", "sum"),
            summarized=("has_summary", "sum"),
        )
        .reset_index()
    )

    coverage["transcript_coverage"] = (
        coverage["transcript_backed"] / coverage["videos"] * 100
    ).round(1)

    st.dataframe(coverage, use_container_width=True)

    st.subheader("Topic Landscape")

    topic_counts = build_topic_counts(df)

    if topic_counts.empty:
        st.info("No topic data yet. Summarize transcript-backed videos first.")
    else:
        st.bar_chart(topic_counts.set_index("topic")["count"])

    st.subheader("Stance Distribution")

    stance_counts = (
        df[df["has_summary"]]
        .groupby("stance")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )

    if stance_counts.empty:
        st.info("No stance data yet.")
    else:
        st.bar_chart(stance_counts.set_index("stance")["count"])

    st.subheader("Latest Summarized Videos")

    latest_summarized = df[df["has_summary"]].sort_values(
        "published_at", ascending=False
    )

    if latest_summarized.empty:
        st.info("No summarized videos yet.")
    else:
        st.dataframe(
            latest_summarized[
                [
                    "date",
                    "channel_name",
                    "title",
                    "primary_topics_display",
                    "stance",
                    "technical_depth",
                    "confidence_score",
                    "url",
                ]
            ],
            use_container_width=True,
        )


with tab_explorer:
    st.subheader("Video Explorer")
    st.caption(f"Showing {len(filtered)} of {len(df)} videos after filters.")

    if filtered.empty:
        st.info("No videos match the selected filters.")
    else:
        for _, row in filtered.iterrows():
            show_video_card(row)


with tab_raw:
    st.subheader("Raw Data Table")

    raw_columns = [
        "date",
        "channel_name",
        "title",
        "transcript_available",
        "transcript_source",
        "transcript_chars",
        "speaker",
        "primary_topics_display",
        "models_display",
        "companies_display",
        "claims_display",
        "summary",
        "stance",
        "audience_type",
        "technical_depth",
        "confidence_score",
        "url",
    ]

    st.dataframe(
        filtered[raw_columns],
        use_container_width=True,
        hide_index=True,
    )
