import json
import os
import sqlite3
from typing import Any

from dotenv import load_dotenv
from supabase import Client, create_client


load_dotenv()

DATABASE_PATH = os.getenv("DATABASE_PATH", "llm_youtube_tracker.sqlite3")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")


JSON_COLUMNS = {
    "primary_topics",
    "secondary_topics",
    "models_mentioned",
    "companies_mentioned",
    "main_claims",
    "evidence_quotes",
}


def get_supabase_client() -> Client:
    if not SUPABASE_URL:
        raise ValueError("Missing SUPABASE_URL in .env")

    if not SUPABASE_SERVICE_ROLE_KEY:
        raise ValueError("Missing SUPABASE_SERVICE_ROLE_KEY in .env")

    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


def parse_json_if_needed(column: str, value: Any) -> Any:
    if column not in JSON_COLUMNS:
        return value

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


def fetch_sqlite_rows(
    conn: sqlite3.Connection,
    query: str,
) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    cursor = conn.execute(query)
    rows = cursor.fetchall()

    records: list[dict[str, Any]] = []

    for row in rows:
        record = {}

        for key in row.keys():
            record[key] = parse_json_if_needed(key, row[key])

        records.append(record)

    return records


def upsert_records(
    client: Client,
    table_name: str,
    records: list[dict[str, Any]],
    conflict_column: str,
) -> None:
    if not records:
        print(f"[OK] No rows to sync for {table_name}.")
        return

    print(f"[INFO] Syncing {len(records)} rows to Supabase table: {table_name}")

    # Supabase upsert supports on_conflict for unique/primary key columns.
    # We keep batches small for reliability.
    batch_size = 100

    for start in range(0, len(records), batch_size):
        batch = records[start : start + batch_size]

        response = (
            client.table(table_name)
            .upsert(batch, on_conflict=conflict_column)
            .execute()
        )

        if hasattr(response, "data"):
            print(f"[OK] Synced batch {start // batch_size + 1}: {len(batch)} rows")
        else:
            print(f"[WARN] Sync response for {table_name}: {response}")


def run_supabase_sync() -> None:
    client = get_supabase_client()
    conn = sqlite3.connect(DATABASE_PATH)

    channels = fetch_sqlite_rows(
        conn,
        """
        SELECT channel_id, name, handle, category, created_at
        FROM channels
        WHERE channel_id IS NOT NULL
        """,
    )

    videos = fetch_sqlite_rows(
        conn,
        """
        SELECT
            video_id,
            channel_id,
            channel_name,
            title,
            description,
            published_at,
            url,
            fetched_at
        FROM videos
        WHERE video_id IS NOT NULL
        """,
    )

    transcripts = fetch_sqlite_rows(
        conn,
        """
        SELECT
            video_id,
            transcript_text,
            transcript_source,
            language,
            transcript_available,
            fetched_at
        FROM transcripts
        WHERE video_id IS NOT NULL
        """,
    )

    summaries = fetch_sqlite_rows(
        conn,
        """
        SELECT
            video_id,
            speaker,
            primary_topics,
            secondary_topics,
            models_mentioned,
            companies_mentioned,
            main_claims,
            summary,
            stance,
            audience_type,
            technical_depth,
            evidence_quotes,
            relation_to_other_channels,
            confidence_score,
            processed_at
        FROM summaries
        WHERE video_id IS NOT NULL
        """,
    )

    conn.close()

    upsert_records(client, "channels", channels, "channel_id")
    upsert_records(client, "videos", videos, "video_id")
    upsert_records(client, "transcripts", transcripts, "video_id")
    upsert_records(client, "summaries", summaries, "video_id")

    print("[DONE] Supabase sync complete.")
