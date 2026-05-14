import os
import sqlite3

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

DATABASE_PATH = os.getenv("DATABASE_PATH", "llm_youtube_tracker.sqlite3")

st.set_page_config(
    page_title="LLM YouTube Landscape Tracker",
    layout="wide"
)

st.title("LLM YouTube Landscape Tracker")
st.caption("Transcript-grounded tracker for popular YouTube channels covering LLMs.")

if not os.path.exists(DATABASE_PATH):
    st.warning("Database not found yet. Run the pipeline first.")
    st.stop()

conn = sqlite3.connect(DATABASE_PATH)

query = """
SELECT
    v.published_at,
    v.channel_name,
    v.title,
    s.speaker,
    s.primary_topics,
    s.models_mentioned,
    s.main_claims,
    s.summary,
    s.stance,
    s.technical_depth,
    v.url
FROM videos v
LEFT JOIN summaries s
ON v.video_id = s.video_id
ORDER BY v.published_at DESC
"""

df = pd.read_sql_query(query, conn)

st.subheader("Tracked Videos")
st.dataframe(df, use_container_width=True)

conn.close()
