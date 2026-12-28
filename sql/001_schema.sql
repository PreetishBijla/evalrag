CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE chunks (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_path  text    NOT NULL,
    heading_path text[]  NOT NULL DEFAULT '{}',
    chunk_index  integer NOT NULL,
    content      text    NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (
                     to_tsvector('english', content) || to_tsvector('simple', content)
                 ) STORED,
    content_hash text    NOT NULL,
    token_count  integer NOT NULL,
    embedding    vector(384) NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_path, content_hash)
);
CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops);  -- meaning search
CREATE INDEX ON chunks USING gin (tsv);

-- tsv uses english (word variations) and simple (exact words).

CREATE TABLE semantic_cache (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    query_text      text        NOT NULL,
    query_embedding vector(384) NOT NULL,
    response        jsonb       NOT NULL,
    config_hash     text        NOT NULL,  -- changes when models or settings change
    created_at      timestamptz NOT NULL DEFAULT now(),
    expires_at      timestamptz NOT NULL
);
CREATE INDEX ON semantic_cache (config_hash, expires_at);

CREATE TABLE query_logs (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    query_text         text    NOT NULL,
    cache_hit          boolean NOT NULL,
    embed_ms           real    NOT NULL,
    retrieve_ms        real,   -- empty if that step was skipped
    rerank_ms          real,
    llm_ms             real,
    total_ms           real    NOT NULL,
    prompt_tokens      integer,
    completion_tokens  integer,
    estimated_cost_usd numeric(12, 8) NOT NULL DEFAULT 0,
    created_at         timestamptz NOT NULL DEFAULT now()
);
