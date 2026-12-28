# EvalRAG

[![CI](https://github.com/PreetishBijla/evalrag/actions/workflows/ci.yml/badge.svg)](https://github.com/PreetishBijla/evalrag/actions/workflows/ci.yml)

A Retrieval-Augmented Generation backend that answers questions about PostgreSQL
from its documentation. Written in plain Python, without LangChain or LlamaIndex.

## How it works

**Ingestion:** split pages by heading, pack them into token-limited chunks, embed
them with `bge-small-en-v1.5` and store them in Postgres. Unchanged chunks are
skipped when a page is ingested again.

**Answering:**

1. Check the semantic cache.
2. Run meaning search (pgvector, HNSW) and word search (full-text, GIN).
3. Merge the two lists with Reciprocal Rank Fusion.
4. Rerank the top 20 with a cross-encoder and keep 5.
5. Refuse if the best score is too low.
6. Ask Gemini to answer from those chunks, with citations.
7. Log time per stage, tokens and estimated cost.

## Evaluation

30 questions over 15 documentation pages, 24 of them answerable.

| Method | hit@1 | hit@5 | MRR |
|---|---|---|---|
| Word search | 62% | 83% | 0.72 |
| Meaning search | 88% | 100% | 0.92 |
| Hybrid (RRF) | 75% | 96% | 0.83 |
| Hybrid + reranker | 83% | 100% | 0.89 |

Meaning search alone did better than the full hybrid pipeline on this set. The
reasons and the limits of these numbers are in
[docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md).

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and a
[Gemini API key](https://aistudio.google.com/apikey). Commands are for PowerShell.

```powershell
docker compose up -d --wait
uv sync
$env:GEMINI_API_KEY = "your-key"
uv run python -m evalrag
```

In a second terminal, load the documentation and ask a question:

```powershell
uv run python scripts/load_docs.py
$body = @{ question = "how do I leave a table out of a dump?" } | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/ask -Method Post -ContentType "application/json" -Body $body
```

| Endpoint | What it does |
|---|---|
| `GET /health` | checks the database connection |
| `POST /ingest` | stores a Markdown document |
| `POST /search` | returns the best chunks |
| `POST /ask` | answers with citations, or refuses |

```powershell
uv run pytest                        # tests, needs the database running
uv run python eval/run_retrieval.py  # retrieval scores, needs the documents loaded
```

## Limitations

- There is no authentication, and the database password is for local use only.
- Failed requests are not logged.
- Citations are not checked against what the source actually says.
- The cache's guard against opposite questions is a simple word list.
