import json
import os
import sqlite3
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")


TOPIC_TAXONOMY = [
    "model_releases",
    "reasoning_models",
    "ai_agents",
    "rag",
    "open_source_llms",
    "ai_coding",
    "multimodal_ai",
    "benchmarks",
    "ai_safety",
    "enterprise_adoption",
    "inference_cost",
    "hardware_compute",
    "regulation",
    "prompt_engineering",
    "llm_apps",
    "research_papers",
]


def get_llm_client() -> OpenAI:
    if LLM_PROVIDER == "ollama":
        return OpenAI(
            base_url=OLLAMA_BASE_URL,
            api_key="ollama",
        )

    if not OPENAI_API_KEY or OPENAI_API_KEY == "your_openai_api_key_here":
        raise ValueError("Missing OPENAI_API_KEY in .env")

    return OpenAI(api_key=OPENAI_API_KEY)

def get_transcripts_missing_summaries(
    conn: sqlite3.Connection,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Get videos with available transcripts but no summary yet.
    """
    cursor = conn.execute(
        """
        SELECT
            v.video_id,
            v.channel_name,
            v.title,
            v.description,
            v.published_at,
            t.transcript_text,
            t.transcript_source
        FROM videos v
        JOIN transcripts t
            ON v.video_id = t.video_id
        LEFT JOIN summaries s
            ON v.video_id = s.video_id
        WHERE t.transcript_available = 1
            AND s.video_id IS NULL
        ORDER BY v.published_at DESC
        LIMIT ?
        """,
        (limit,),
    )

    rows = cursor.fetchall()

    return [
        {
            "video_id": row[0],
            "channel_name": row[1],
            "title": row[2],
            "description": row[3],
            "published_at": row[4],
            "transcript_text": row[5],
            "transcript_source": row[6],
        }
        for row in rows
    ]


def trim_transcript(transcript: str, max_chars: int = 8000) -> str:
    """
    Keep the transcript within a safe prompt size.
    For long videos, use the beginning and ending sections.
    """
    transcript = transcript.strip()

    if len(transcript) <= max_chars:
        return transcript

    half = max_chars // 2

    return (
        transcript[:half]
        + "\n\n[... middle of transcript omitted for length ...]\n\n"
        + transcript[-half:]
    )


def extract_json_from_response(text: str) -> dict[str, Any]:
    """
    Parse JSON output. Handles minor formatting issues.
    """
    text = text.strip()

    if text.startswith("```json"):
        text = text.removeprefix("```json").removesuffix("```").strip()
    elif text.startswith("```"):
        text = text.removeprefix("```").removesuffix("```").strip()

    return json.loads(text)


def summarize_video_with_llm(
    client: OpenAI,
    video: dict[str, Any],
) -> dict[str, Any]:
    transcript = trim_transcript(video["transcript_text"])

    prompt = f"""
You are building an LLM YouTube landscape tracker.

Analyze the video transcript below and return ONLY valid JSON.

Video metadata:
- Channel: {video["channel_name"]}
- Title: {video["title"]}
- Published at: {video["published_at"]}
- Transcript source: {video["transcript_source"]}

Allowed topic taxonomy:
{TOPIC_TAXONOMY}

Return JSON with exactly these keys:
{{
  "speaker": "speaker or creator name if inferable, otherwise channel name",
  "primary_topics": ["choose 1-3 from taxonomy"],
  "secondary_topics": ["choose 0-5 from taxonomy"],
  "models_mentioned": ["models explicitly mentioned, e.g. GPT-5, Claude, Gemini"],
  "companies_mentioned": ["companies explicitly mentioned, e.g. OpenAI, Anthropic"],
  "main_claims": ["3-5 transcript-grounded claims"],
  "summary": "5-7 sentence transcript-grounded summary",
  "stance": "optimistic | skeptical | neutral | mixed",
  "audience_type": "builders | researchers | investors | general_ai_users | business_leaders | mixed",
  "technical_depth": "low | medium | high",
  "evidence_quotes": [
    {{
      "quote": "short exact quote from transcript",
      "supports": "which claim it supports"
    }}
  ],
  "relation_to_other_channels": "briefly explain how this channel/video style relates to other LLM YouTube channels",
  "confidence_score": 0.0
}}

Rules:
- Base the answer on the transcript, not just the title.
- Do not invent model names or companies.
- If something is unclear, say so.
- Keep evidence quotes short.
- confidence_score should be between 0 and 1.

Transcript:
\"\"\"
{transcript}
\"\"\"
""".strip()

    response = client.chat.completions.create(
        model=OLLAMA_MODEL if LLM_PROVIDER == "ollama" else OPENAI_MODEL,
        messages=[
            {
                "role": "system",
                "content": "You produce strict JSON for transcript-grounded video analysis.",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )

    content = response.choices[0].message.content

    if content is None:
        raise ValueError("OpenAI returned empty content")

    return extract_json_from_response(content)


def list_to_json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def upsert_summary(
    conn: sqlite3.Connection,
    video_id: str,
    summary_data: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO summaries (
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
            confidence_score
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            speaker = excluded.speaker,
            primary_topics = excluded.primary_topics,
            secondary_topics = excluded.secondary_topics,
            models_mentioned = excluded.models_mentioned,
            companies_mentioned = excluded.companies_mentioned,
            main_claims = excluded.main_claims,
            summary = excluded.summary,
            stance = excluded.stance,
            audience_type = excluded.audience_type,
            technical_depth = excluded.technical_depth,
            evidence_quotes = excluded.evidence_quotes,
            relation_to_other_channels = excluded.relation_to_other_channels,
            confidence_score = excluded.confidence_score,
            processed_at = CURRENT_TIMESTAMP
        """,
        (
            video_id,
            summary_data.get("speaker", ""),
            list_to_json_text(summary_data.get("primary_topics", [])),
            list_to_json_text(summary_data.get("secondary_topics", [])),
            list_to_json_text(summary_data.get("models_mentioned", [])),
            list_to_json_text(summary_data.get("companies_mentioned", [])),
            list_to_json_text(summary_data.get("main_claims", [])),
            summary_data.get("summary", ""),
            summary_data.get("stance", ""),
            summary_data.get("audience_type", ""),
            summary_data.get("technical_depth", ""),
            list_to_json_text(summary_data.get("evidence_quotes", [])),
            summary_data.get("relation_to_other_channels", ""),
            float(summary_data.get("confidence_score", 0.0)),
        ),
    )


def run_summary_pipeline(
    conn: sqlite3.Connection,
    limit: int = 5,
) -> None:
    videos = get_transcripts_missing_summaries(conn, limit=limit)

    if not videos:
        print("[OK] No transcript-backed videos missing summaries.")
        return

    client = get_llm_client()

    print(f"\n[INFO] Summarizing {len(videos)} transcript-backed videos...")

    success_count = 0
    failure_count = 0

    for video in videos:
        print(f"\n[INFO] Summarizing: {video['channel_name']} | {video['title'][:80]}")

        try:
            summary_data = summarize_video_with_llm(client, video)
            upsert_summary(conn, video["video_id"], summary_data)
            conn.commit()

            success_count += 1
            print(
                f"[OK] Summary saved | "
                f"topics={summary_data.get('primary_topics', [])} | "
                f"confidence={summary_data.get('confidence_score', 0)}"
            )

        except Exception as error:
            failure_count += 1
            print(f"[ERROR] Failed to summarize {video['video_id']}: {type(error).__name__}: {error}")

    print(
        f"\n[DONE] Summary pipeline complete. "
        f"Success: {success_count}, failed: {failure_count}"
    )
