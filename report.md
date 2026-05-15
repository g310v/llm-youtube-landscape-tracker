# Report: LLM YouTube Landscape Tracker

## 1. Problem Statement

The LLM ecosystem changes quickly, and much of the public discussion happens through YouTube creators who cover model releases, AI agents, benchmarks, safety, compute, and business implications. However, these discussions are fragmented across channels, and video titles alone often do not capture what the creator actually says.

The goal of this project is to build an automated LLM YouTube landscape tracker that follows selected YouTube channels, collects recent videos, retrieves transcript or caption content where available, summarizes transcript-backed content using AI, categorizes videos by LLM themes, and presents the results in a public dashboard.

The key requirement is that the table should reflect what creators actually say in videos, not only title or thumbnail information. Therefore, the system only generates summaries when transcript text is available. If transcript extraction fails or captions are unavailable, the video is still tracked, but it is marked as transcript-unavailable.

## 2. Methodology

### 2.1 Channel Selection

The prototype tracks a small set of popular AI and LLM-related YouTube channels:

- AI Explained
- Matt Wolfe
- Wes Roth
- Matthew Berman
- Yannic Kilcher
- Two Minute Papers

These channels were selected because they represent different parts of the LLM YouTube landscape:

- Fast AI news and tool coverage
- Technical model explanation
- Research commentary
- Creator-led LLM analysis
- Public-facing model release discussion

This makes the dashboard useful for comparing how different creator types cover similar LLM themes.

### 2.2 Data Collection

The metadata pipeline uses the YouTube Data API to resolve channel handles, identify each channel's uploads playlist, and fetch recent videos. For each video, the pipeline stores:

- video ID
- channel name
- title
- description
- publish date
- video URL
- fetch timestamp

The local development database is SQLite. Processed results are later synced to Supabase for public dashboard access.

### 2.3 Transcript Retrieval

The transcript pipeline attempts to retrieve captions or transcripts for each video using a fallback chain:

1. `youtube-transcript-api`
2. `yt-dlp` subtitle fallback
3. mark transcript as unavailable if both fail

For each video, the system records:

- whether transcript text is available
- transcript source
- language
- transcript character length
- failure reason, when unavailable

This design prevents the system from producing unsupported summaries from titles alone.

### 2.4 AI Summarization and Classification

The summarization pipeline processes only videos with available transcript text. The current implementation uses a local LLM through Ollama, which avoids dependency on paid API credits and keeps the summarization layer modular.

For each transcript-backed video, the AI generates structured JSON containing:

- speaker or creator name
- primary topics
- secondary topics
- models mentioned
- companies mentioned
- transcript-grounded main claims
- summary
- stance
- audience type
- technical depth
- evidence quotes
- relationship to other LLM channels
- confidence score

The topic taxonomy includes:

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

### 2.5 Data Storage and Hosting

The project uses two storage layers:

1. **SQLite** for local development and debugging
2. **Supabase** for cloud persistence and public dashboard access

The public dashboard is built with Streamlit and deployed online. It reads from Supabase through a dashboard view that joins videos, transcripts, and summaries.

The dashboard includes:

- overall metrics
- transcript coverage by channel
- topic landscape
- stance distribution
- video explorer
- transcript evidence
- raw table for reviewer inspection

## 3. System Architecture

```text
YouTube Channel List
        ↓
YouTube Data API
        ↓
Video Metadata Table
        ↓
Transcript Retrieval
        ↓
Transcript Table
        ↓
Local LLM Summarization via Ollama
        ↓
Summary Table
        ↓
Supabase Sync
        ↓
Public Streamlit Dashboard
```

The pipeline is modular and can be run stage by stage:

```bash
python -m pipeline.run_pipeline --mode metadata
python -m pipeline.run_pipeline --mode transcripts
python -m pipeline.run_pipeline --mode summaries
python -m pipeline.run_pipeline --mode sync
python -m pipeline.run_pipeline --mode all
```

This structure makes it easier to debug, demonstrate, and extend.

## 4. Evaluation Dataset

The prototype evaluation uses a small live sample collected from the configured YouTube channels.

Current sample:

| Item | Count |
|---|---:|
| Channels configured | 6 |
| Recent videos fetched | 30 |
| Transcript-backed videos | 3 |
| Summarized videos | 3 |

The transcript-backed videos include videos from AI Explained, Matt Wolfe, and Two Minute Papers. These provide a small but diverse initial test set across technical explanation, news commentary, and research-style AI coverage.

## 5. Evaluation Methods

The system is evaluated across five dimensions.

### 5.1 Metadata Collection Coverage

This checks whether the system can resolve configured channels and fetch recent videos.

Metrics:

- number of channels configured
- number of channels successfully resolved
- number of videos fetched
- whether each video has a valid YouTube URL

### 5.2 Transcript Retrieval Coverage

This checks whether videos can be grounded in actual transcript content.

Metrics:

- number of videos with available transcripts
- transcript availability rate
- transcript source distribution
- number of unavailable or blocked transcripts
- whether unavailable transcripts are marked clearly

### 5.3 Summarization Completion

This checks whether transcript-backed videos are summarized successfully.

Metrics:

- number of transcript-backed videos
- number of summarized videos
- summary completion rate over transcript-backed videos

### 5.4 Summary Faithfulness Spot Check

For the summarized videos, the output includes short transcript evidence quotes. These evidence quotes are used for manual spot checking.

A summary is considered acceptable if:

- the main claims are supported by transcript evidence
- models and companies are explicitly mentioned in the transcript
- topics are reasonable based on the transcript
- the summary does not rely only on the title

### 5.5 Robustness

This checks whether the system handles external failures gracefully.

Robustness criteria:

- YouTube metadata failures do not crash the entire pipeline
- transcript blocking does not crash the pipeline
- unavailable transcripts are tracked instead of ignored
- summaries are generated only for transcript-backed videos
- cloud sync can be run independently

## 6. Experimental Results

### 6.1 Pipeline Results

| Metric | Result |
|---|---:|
| Channels configured | 6 |
| Videos fetched | 30 |
| Transcript-backed videos | 3 |
| Summarized videos | 3 |
| Public dashboard deployed | Yes |
| Supabase sync completed | Yes |

### 6.2 Transcript Results

Transcript extraction worked for a subset of videos and failed for others due to YouTube bot protection, SSL/network instability, or unavailable captions. The system records these failures instead of fabricating summaries.

This behavior is important because the assignment requires transcript-grounded analysis. The system avoids summarizing videos when transcript content is not available.

### 6.3 Summarization Results

The summarization pipeline successfully generated structured summaries for the transcript-backed videos using a local LLM through Ollama.

The generated fields include:

- topics
- mentioned models
- mentioned companies
- main claims
- summary
- stance
- technical depth
- confidence score
- evidence quotes

The summarized videos are displayed in the public dashboard and synced to Supabase.

### 6.4 Dashboard Results

The deployed dashboard provides:

- a high-level count of tracked videos
- transcript-backed video count
- summarized video count
- transcript coverage by channel
- topic landscape visualization
- stance distribution
- searchable video explorer
- transcript evidence expanders
- raw data table

This provides clear evidence of the online output and allows reviewers to inspect how the data is collected and processed.

## 7. Discussion

The project demonstrates a working end-to-end pipeline from YouTube metadata collection to transcript-grounded AI summarization and public dashboard deployment.

A key practical challenge was transcript availability. Some YouTube videos block automated transcript extraction or require bot verification. Instead of bypassing this with personal browser cookies, the system treats transcript extraction as a best-effort process and records failure reasons. This makes the output more reliable and avoids unsupported title-based summaries.

Another challenge was external AI API quota. To avoid dependency on paid credits, the project uses a local LLM through Ollama. This keeps the AI summarization component working without requiring paid API access and makes the architecture more portable.

## 8. Limitations

The current prototype has several limitations:

1. The transcript-backed dataset is small because many videos were blocked by YouTube bot protection.
2. The local LLM is smaller than commercial models, so summaries may be less detailed or less consistent.
3. The dashboard currently focuses on recent videos only.
4. The channel relationship analysis is generated per video rather than through a full embedding-based similarity graph.
5. Scheduled cloud updates are not fully implemented because local Ollama summarization does not naturally run inside a basic hosted GitHub Actions workflow.

## 9. Future Work

Future improvements include:

- adding a more reliable transcript provider
- adding manual transcript upload fallback
- adding embedding-based video similarity
- adding creator positioning maps
- adding a weekly trend summary
- adding alerts for major model releases
- running summarization through a cloud-hosted model
- adding a larger manually labeled evaluation dataset
- implementing GitHub Actions for metadata and sync updates
- separating local summarization from cloud scheduling

## 10. Conclusion

This project builds a working LLM YouTube landscape tracker that collects YouTube metadata, retrieves transcript-backed content where available, summarizes videos using a local AI model, stores results in Supabase, and presents them on a public Streamlit dashboard.

The system is designed to be honest about data availability: videos without accessible transcripts are tracked but not summarized. This keeps the analysis grounded in what creators actually say and avoids relying only on titles or thumbnails.

Live dashboard: **https://gelov-llm-youtube-landscape-tracker.streamlit.app/**

GitHub repository: **https://github.com/g310v/llm-youtube-landscape-tracker**
