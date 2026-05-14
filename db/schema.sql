CREATE TABLE IF NOT EXISTS channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT UNIQUE,
    name TEXT NOT NULL,
    handle TEXT,
    category TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id TEXT UNIQUE NOT NULL,
    channel_id TEXT,
    channel_name TEXT,
    title TEXT,
    description TEXT,
    published_at TEXT,
    url TEXT,
    fetched_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS transcripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id TEXT UNIQUE NOT NULL,
    transcript_text TEXT,
    transcript_source TEXT,
    language TEXT,
    transcript_available INTEGER DEFAULT 0,
    fetched_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id TEXT UNIQUE NOT NULL,
    speaker TEXT,
    primary_topics TEXT,
    secondary_topics TEXT,
    models_mentioned TEXT,
    companies_mentioned TEXT,
    main_claims TEXT,
    summary TEXT,
    stance TEXT,
    audience_type TEXT,
    technical_depth TEXT,
    evidence_quotes TEXT,
    relation_to_other_channels TEXT,
    confidence_score REAL,
    processed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
