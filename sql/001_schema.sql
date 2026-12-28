CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE chunks (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_path  text    NOT NULL,
    heading_path text[]  NOT NULL DEFAULT '{}',
    chunk_index  integer NOT NULL,
    content      text    NOT NULL,
    content_hash text    NOT NULL,
    token_count  integer NOT NULL,
    embedding    vector(384) NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_path, content_hash)
);

-- TODO 1: add a generated, stored column `tsv` built from content.
--         Choose 'english', 'simple', or both, and write down why.
-- TODO 2: HNSW index on embedding. Which operator class matches <=> ?
-- TODO 3: GIN index on tsv.
-- TODO 4: table semantic_cache: id, query_text, query_embedding, response (jsonb),
--         config_hash, created_at, expires_at. What should be indexed?
-- TODO 5: table query_logs: id, query_text, cache_hit, embed_ms, retrieve_ms,
--         rerank_ms, llm_ms, total_ms, prompt_tokens, completion_tokens,
--         estimated_cost_usd, created_at. Which stages can be NULL?
