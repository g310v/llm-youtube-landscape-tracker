import time
import json
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
)


def get_videos_missing_transcripts(
    conn: sqlite3.Connection,
    limit: int = 20,
) -> list[dict[str, str]]:
    cursor = conn.execute(
        """
        SELECT v.video_id, v.title, v.channel_name
        FROM videos v
        LEFT JOIN transcripts t
        ON v.video_id = t.video_id
        WHERE t.video_id IS NULL
        ORDER BY v.published_at DESC
        LIMIT ?
        """,
        (limit,),
    )

    rows = cursor.fetchall()

    return [
        {
            "video_id": row[0],
            "title": row[1],
            "channel_name": row[2],
        }
        for row in rows
    ]


def transcript_to_text(fetched_transcript: Any) -> str:
    lines: list[str] = []

    for snippet in fetched_transcript:
        if hasattr(snippet, "text"):
            text = snippet.text
        elif isinstance(snippet, dict):
            text = snippet.get("text", "")
        else:
            text = str(snippet)

        text = text.replace("\n", " ").strip()

        if text:
            lines.append(text)

    return " ".join(lines)


def fetch_with_youtube_transcript_api(
    video_id: str,
) -> tuple[bool, str, str, str]:
    try:
        ytt_api = YouTubeTranscriptApi()
        fetched_transcript = ytt_api.fetch(video_id, languages=["en", "en-US", "en-GB"])

        transcript_text = transcript_to_text(fetched_transcript)

        language = getattr(fetched_transcript, "language_code", "unknown")
        is_generated = getattr(fetched_transcript, "is_generated", None)

        if is_generated is True:
            transcript_source = "youtube_transcript_api_auto_caption"
        elif is_generated is False:
            transcript_source = "youtube_transcript_api_manual_caption"
        else:
            transcript_source = "youtube_transcript_api_caption"

        if not transcript_text.strip():
            return False, "", "youtube_transcript_api_empty", "unknown"

        return True, transcript_text, transcript_source, language

    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as error:
        return False, "", f"youtube_transcript_api_{type(error).__name__}", "unknown"

    except Exception as error:
        return (
            False,
            "",
            f"youtube_transcript_api_unexpected:{type(error).__name__}",
            "unknown",
        )


def clean_vtt_text(vtt_text: str) -> str:
    """
    Convert VTT subtitle file content into readable plain text.
    This removes timestamps, metadata, and duplicate repeated caption lines.
    """
    lines: list[str] = []
    seen_recent: set[str] = set()

    for raw_line in vtt_text.splitlines():
        line = raw_line.strip()

        if not line:
            continue

        if line.startswith("WEBVTT"):
            continue

        if line.startswith("Kind:") or line.startswith("Language:"):
            continue

        if "-->" in line:
            continue

        if line.isdigit():
            continue

        # Remove simple VTT tags.
        line = line.replace("<c>", "").replace("</c>", "")
        line = line.replace("&amp;", "&")

        # Avoid repeated caption fragments.
        if line in seen_recent:
            continue

        lines.append(line)
        seen_recent.add(line)

        if len(seen_recent) > 80:
            seen_recent.clear()

    return " ".join(lines)


def fetch_with_ytdlp(video_id: str) -> tuple[bool, str, str, str]:
    """
    Fallback method:
    Use yt-dlp to download subtitles/auto-subtitles without downloading video.
    """
    video_url = f"https://www.youtube.com/watch?v={video_id}"

    with tempfile.TemporaryDirectory() as tmpdir:
        output_template = str(Path(tmpdir) / "%(id)s.%(ext)s")

        command = [
            "yt-dlp",
            "--skip-download",
            "--write-auto-subs",
            "--write-subs",
            "--sub-langs",
            "en,en-US,en-GB",
            "--sub-format",
            "vtt",
            "-o",
            output_template,
            video_url,
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=60,
            )

            if result.returncode != 0:
                error_msg = (result.stderr or result.stdout).strip().splitlines()
                short_error = error_msg[-1][:160] if error_msg else "unknown"
                return False, "", f"ytdlp_failed:{short_error}", "unknown"

            subtitle_files = list(Path(tmpdir).glob("*.vtt"))

            if not subtitle_files:
                return False, "", "ytdlp_no_subtitle_file", "unknown"

            # Prefer English subtitle file.
            subtitle_file = subtitle_files[0]
            vtt_text = subtitle_file.read_text(encoding="utf-8", errors="ignore")
            transcript_text = clean_vtt_text(vtt_text)

            if not transcript_text.strip():
                return False, "", "ytdlp_empty_subtitle", "unknown"

            return True, transcript_text, "yt_dlp_caption_fallback", "en"

        except subprocess.TimeoutExpired:
            return False, "", "ytdlp_timeout", "unknown"

        except Exception as error:
            return False, "", f"ytdlp_unexpected:{type(error).__name__}", "unknown"


def fetch_transcript_for_video(video_id: str) -> tuple[bool, str, str, str]:
    """
    Fetch transcript using a fallback chain.

    Order:
    1. youtube-transcript-api
    2. yt-dlp subtitles / auto-subtitles
    """
    available, text, source, language = fetch_with_youtube_transcript_api(video_id)

    if available:
        return available, text, source, language

    first_error_source = source

    available, text, source, language = fetch_with_ytdlp(video_id)

    if available:
        return available, text, source, language

    return False, "", f"{first_error_source} | {source}", "unknown"


def upsert_transcript(
    conn: sqlite3.Connection,
    video_id: str,
    transcript_text: str,
    transcript_source: str,
    language: str,
    transcript_available: bool,
) -> None:
    conn.execute(
        """
        INSERT INTO transcripts (
            video_id,
            transcript_text,
            transcript_source,
            language,
            transcript_available
        )
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            transcript_text = excluded.transcript_text,
            transcript_source = excluded.transcript_source,
            language = excluded.language,
            transcript_available = excluded.transcript_available,
            fetched_at = CURRENT_TIMESTAMP
        """,
        (
            video_id,
            transcript_text,
            transcript_source,
            language,
            1 if transcript_available else 0,
        ),
    )

def run_transcript_pipeline(
    conn: sqlite3.Connection,
    limit: int = 20,
) -> None:
    videos = get_videos_missing_transcripts(conn, limit=limit)

    if not videos:
        print("[OK] No videos missing transcripts.")
        return

    print(f"\n[INFO] Fetching transcripts for {len(videos)} videos...")

    available_count = 0
    unavailable_count = 0

    for video in videos:
        video_id = video["video_id"]
        title = video["title"]
        channel_name = video["channel_name"]

        print(f"\n[INFO] Transcript: {channel_name} | {title[:80]}")

        available, text, source, language = fetch_transcript_for_video(video_id)

        upsert_transcript(
            conn=conn,
            video_id=video_id,
            transcript_text=text,
            transcript_source=source,
            language=language,
            transcript_available=available,
        )

        conn.commit()

        if available:
            available_count += 1
            print(f"[OK] Transcript fetched: {len(text)} chars | {source} | {language}")
        else:
            unavailable_count += 1
            print(f"[WARN] Transcript unavailable: {source}")

        time.sleep(3)

    print(
        f"\n[DONE] Transcript fetch complete. "
        f"Available: {available_count}, unavailable: {unavailable_count}"
    )
