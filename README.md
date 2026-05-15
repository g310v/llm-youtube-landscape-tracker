# LLM YouTube Landscape Tracker

A live dashboard that tracks popular YouTube channels covering large language models (LLMs), collects video metadata, retrieves available captions/transcripts, summarizes transcript-backed videos with a local LLM, and categorizes videos by LLM themes.

## Live Demo

Dashboard: **https://gelov-llm-youtube-landscape-tracker.streamlit.app/**

Repository: **https://github.com/g310v/llm-youtube-landscape-tracker/**

## Project Overview

Popular LLM discussion is spread across many YouTube creators, making it difficult to compare what different channels are saying about model releases, AI agents, benchmarks, compute, safety, and enterprise adoption.

This project builds an automated watcher that:

- Tracks selected LLM/AI-focused YouTube channels
- Fetches recent video metadata using the YouTube Data API
- Retrieves captions/transcripts when available
- Summarizes transcript-backed videos using a local LLM through Ollama
- Categorizes videos into an LLM topic taxonomy
- Stores processed results in Supabase
- Displays the output on a public Streamlit dashboard

The system avoids summarizing unavailable transcripts from titles alone. If a transcript is blocked or unavailable, the row is marked clearly instead of being inferred.

## Architecture

```text
YouTube Channels
      ↓
YouTube Data API
      ↓
Local SQLite Cache
      ↓
Transcript Fetching
      ↓
Local LLM Summarization via Ollama
      ↓
Supabase
      ↓
Public Streamlit Dashboard
```

## Features

- Modular pipeline with separate modes for metadata, transcripts, summaries, and Supabase sync
- Transcript availability tracking
- Transcript source tracking
- LLM topic classification
- Model and company mention extraction
- Main claim extraction
- Transcript-grounded evidence quotes
- Channel comparison notes
- Supabase-backed public dashboard
- Local SQLite cache for development

## Tracked Channels

The current prototype tracks channels such as:

- AI Explained
- Matt Wolfe
- Wes Roth
- Matthew Berman
- Yannic Kilcher
- Two Minute Papers

These channels were selected to represent a mix of AI news, technical explanation, research commentary, and creator-led LLM discussion.

## Topic Taxonomy

Videos are categorized into topics such as:

- model releases
- reasoning models
- AI agents
- RAG
- open-source LLMs
- AI coding
- multimodal AI
- benchmarks
- AI safety
- enterprise adoption
- inference cost
- hardware and compute
- regulation
- prompt engineering
- LLM applications
- research papers

## Tech Stack

- Python
- Streamlit
- SQLite
- Supabase
- YouTube Data API
- `youtube-transcript-api`
- `yt-dlp` fallback
- Ollama local LLM
- pandas

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/llm-youtube-landscape-tracker.git
cd llm-youtube-landscape-tracker
```

### 2. Create virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file:

```bash
cp .env.example .env
```

Fill in the required values:

```env
YOUTUBE_API_KEY=your_youtube_api_key_here

LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=llama3.2:3b

APP_DATA_SOURCE=supabase
SUPABASE_URL=your_supabase_project_url_here
SUPABASE_READ_KEY=your_supabase_publishable_key_here
SUPABASE_SERVICE_ROLE_KEY=your_supabase_service_role_key_here

DATABASE_PATH=llm_youtube_tracker.sqlite3
```

Do not commit `.env`.

### 5. Start Ollama locally

Install Ollama and pull a local model:

```bash
ollama pull llama3.2:3b
```

Make sure Ollama is running:

```bash
curl http://localhost:11434
```

Expected output:

```text
Ollama is running
```

## Running the Pipeline

Run all stages:

```bash
python -m pipeline.run_pipeline --mode all
```

Run only YouTube metadata collection:

```bash
python -m pipeline.run_pipeline --mode metadata --max-videos-per-channel 5
```

Run only transcript fetching:

```bash
python -m pipeline.run_pipeline --mode transcripts --limit-transcripts 2
```

Run only summarization/classification:

```bash
python -m pipeline.run_pipeline --mode summaries --limit-summaries 5
```

Sync local SQLite data to Supabase:

```bash
python -m pipeline.run_pipeline --mode sync
```

The pipeline is modular so each stage can be demonstrated separately. Transcript fetching is best-effort: if YouTube captions are blocked or unavailable, the row is marked as unavailable instead of being summarized from the title alone.

## Running the Dashboard Locally

```bash
streamlit run app/streamlit_app.py
```

The dashboard can read from either local SQLite or Supabase depending on `APP_DATA_SOURCE`.

Use local SQLite:

```env
APP_DATA_SOURCE=sqlite
```

Use Supabase:

```env
APP_DATA_SOURCE=supabase
```

## Current Prototype Results

Current prototype run:

| Metric | Result |
|---|---:|
| Channels configured | 6 |
| Videos fetched | 30 |
| Transcript-backed videos | 3 |
| Summarized videos | 3 |
| Public dashboard | Yes |
| Supabase sync | Yes |

Transcript extraction is best-effort. Some videos may be blocked by YouTube bot protection or may not expose captions. The system records these cases rather than generating unsupported summaries.

## Limitations

- Transcript extraction depends on caption availability and YouTube access behavior.
- Some YouTube requests may be blocked or require manual retry.
- The local LLM is smaller than commercial frontier models, so summary quality may vary.
- The current prototype summarizes only transcript-backed videos.
- GitHub Actions scheduling is planned but local Ollama summarization is not directly available in a basic hosted CI environment.

## Future Improvements

- Add scheduled cloud updates
- Add better transcript providers
- Add manual transcript upload fallback
- Add creator similarity graph
- Add semantic search over transcripts
- Add alerts for major model releases
- Improve LLM summaries with larger models
- Add a larger manually labeled evaluation dataset

