from pipeline.sync_supabase import run_supabase_sync
import argparse
import os
import sqlite3
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from pipeline.fetch_transcripts import run_transcript_pipeline
from pipeline.summarize import run_summary_pipeline


load_dotenv()

DATABASE_PATH = os.getenv("DATABASE_PATH", "llm_youtube_tracker.sqlite3")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

SCHEMA_PATH = Path("db/schema.sql")
CHANNELS_PATH = Path("data/channels.yaml")

DEFAULT_MAX_VIDEOS_PER_CHANNEL = 5


def initialize_database() -> None:
    """Create SQLite tables if they do not exist."""
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")

    conn = sqlite3.connect(DATABASE_PATH)

    with open(SCHEMA_PATH, "r", encoding="utf-8") as file:
        schema_sql = file.read()

    conn.executescript(schema_sql)
    conn.commit()
    conn.close()

    print(f"[OK] Database initialized at: {DATABASE_PATH}")


def load_channels_config() -> list[dict[str, Any]]:
    """Load tracked channels from data/channels.yaml."""
    if not CHANNELS_PATH.exists():
        raise FileNotFoundError(f"Channels file not found: {CHANNELS_PATH}")

    with open(CHANNELS_PATH, "r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    channels = data.get("channels", [])

    if not channels:
        raise ValueError("No channels found in data/channels.yaml")

    return channels


def get_youtube_client():
    """Create YouTube Data API client."""
    if not YOUTUBE_API_KEY or YOUTUBE_API_KEY == "your_youtube_api_key_here":
        raise ValueError(
            "Missing YouTube API key. Add YOUTUBE_API_KEY to your .env file."
        )

    return build("youtube", "v3", developerKey=YOUTUBE_API_KEY)


def resolve_channel_by_handle(youtube, handle: str) -> dict[str, Any] | None:
    """
    Resolve a YouTube handle to channel metadata.
    """
    handle_candidates = [handle]

    if handle.startswith("@"):
        handle_candidates.append(handle[1:])
    else:
        handle_candidates.append(f"@{handle}")

    for candidate in handle_candidates:
        response = (
            youtube.channels()
            .list(
                part="snippet,contentDetails",
                forHandle=candidate,
                maxResults=1,
            )
            .execute()
        )

        items = response.get("items", [])

        if items:
            return items[0]

    return None


def fetch_latest_videos_from_uploads_playlist(
    youtube,
    uploads_playlist_id: str,
    max_results: int,
) -> list[dict[str, Any]]:
    """Fetch latest videos from a channel uploads playlist."""
    response = (
        youtube.playlistItems()
        .list(
            part="snippet,contentDetails",
            playlistId=uploads_playlist_id,
            maxResults=max_results,
        )
        .execute()
    )

    return response.get("items", [])


def upsert_channel(
    conn: sqlite3.Connection,
    channel_id: str,
    name: str,
    handle: str,
    category: str,
) -> None:
    """Insert or update a channel row."""
    conn.execute(
        """
        INSERT INTO channels (channel_id, name, handle, category)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            name = excluded.name,
            handle = excluded.handle,
            category = excluded.category
        """,
        (channel_id, name, handle, category),
    )


def upsert_video(
    conn: sqlite3.Connection,
    video_id: str,
    channel_id: str,
    channel_name: str,
    title: str,
    description: str,
    published_at: str,
    url: str,
) -> None:
    """Insert or update a video row."""
    conn.execute(
        """
        INSERT INTO videos (
            video_id,
            channel_id,
            channel_name,
            title,
            description,
            published_at,
            url
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            channel_id = excluded.channel_id,
            channel_name = excluded.channel_name,
            title = excluded.title,
            description = excluded.description,
            published_at = excluded.published_at,
            url = excluded.url,
            fetched_at = CURRENT_TIMESTAMP
        """,
        (
            video_id,
            channel_id,
            channel_name,
            title,
            description,
            published_at,
            url,
        ),
    )


def run_youtube_metadata_pipeline(max_videos_per_channel: int) -> None:
    """Main metadata collection pipeline."""
    channels_config = load_channels_config()
    youtube = get_youtube_client()

    conn = sqlite3.connect(DATABASE_PATH)

    total_inserted_or_updated = 0

    for channel_config in channels_config:
        display_name = channel_config["name"]
        handle = channel_config["handle"]
        category = channel_config.get("category", "uncategorized")

        print(f"\n[INFO] Resolving channel: {display_name} ({handle})")

        try:
            channel_item = resolve_channel_by_handle(youtube, handle)

            if channel_item is None:
                print(f"[WARN] Could not resolve channel handle: {handle}")
                continue

            channel_id = channel_item["id"]
            channel_name = channel_item["snippet"]["title"]
            uploads_playlist_id = channel_item["contentDetails"]["relatedPlaylists"][
                "uploads"
            ]

            upsert_channel(
                conn=conn,
                channel_id=channel_id,
                name=channel_name,
                handle=handle,
                category=category,
            )

            print(f"[OK] Resolved: {channel_name}")
            print(f"[INFO] Uploads playlist: {uploads_playlist_id}")

            videos = fetch_latest_videos_from_uploads_playlist(
                youtube=youtube,
                uploads_playlist_id=uploads_playlist_id,
                max_results=max_videos_per_channel,
            )

            for item in videos:
                snippet = item["snippet"]
                content_details = item["contentDetails"]

                video_id = content_details["videoId"]
                title = snippet.get("title", "")
                description = snippet.get("description", "")
                published_at = snippet.get("publishedAt", "")
                url = f"https://www.youtube.com/watch?v={video_id}"

                upsert_video(
                    conn=conn,
                    video_id=video_id,
                    channel_id=channel_id,
                    channel_name=channel_name,
                    title=title,
                    description=description,
                    published_at=published_at,
                    url=url,
                )

                total_inserted_or_updated += 1
                print(f"  - {published_at[:10]} | {title[:80]}")

            conn.commit()

        except HttpError as error:
            print(f"[ERROR] YouTube API error for {display_name}: {error}")
            continue

        except Exception as error:
            print(f"[ERROR] Unexpected error for {display_name}: {error}")
            continue

    conn.close()

    print(f"\n[DONE] Videos inserted/updated: {total_inserted_or_updated}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the LLM YouTube Landscape Tracker pipeline."
    )

    parser.add_argument(
        "--mode",
        choices=["metadata", "transcripts", "summaries", "sync", "all"],
        default="all",
        help="Which pipeline stage to run.",
    )

    parser.add_argument(
        "--max-videos-per-channel",
        type=int,
        default=DEFAULT_MAX_VIDEOS_PER_CHANNEL,
        help="Number of latest videos to fetch per channel during metadata stage.",
    )

    parser.add_argument(
        "--limit-transcripts",
        type=int,
        default=2,
        help="Maximum number of missing transcripts to attempt in one run.",
    )

    parser.add_argument(
        "--limit-summaries",
        type=int,
        default=5,
        help="Maximum number of transcript-backed videos to summarize in one run.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    initialize_database()

    if args.mode in ["metadata", "all"]:
        run_youtube_metadata_pipeline(
            max_videos_per_channel=args.max_videos_per_channel
        )

    if args.mode in ["transcripts", "all"]:
        conn = sqlite3.connect(DATABASE_PATH)
        run_transcript_pipeline(conn, limit=args.limit_transcripts)
        conn.close()

    if args.mode in ["summaries", "all"]:
        conn = sqlite3.connect(DATABASE_PATH)
        run_summary_pipeline(conn, limit=args.limit_summaries)
        conn.close()
    if args.mode in ["sync", "all"]:
        run_supabase_sync()


if __name__ == "__main__":
    main()
