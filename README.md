# EvalRAG

[![CI](https://github.com/PreetishBijla/evalrag/actions/workflows/ci.yml/badge.svg)](https://github.com/PreetishBijla/evalrag/actions/workflows/ci.yml)

A Retrieval-Augmented Generation backend that answers questions about PostgreSQL
from its documentation. Written in plain Python, without LangChain or LlamaIndex.

## Architecture

```mermaid
flowchart LR
    U["Client"] --> API["FastAPI app"]
    L["load_docs.py"] -->|"POST /ingest"| API
    API --> E["Embedding model<br/>bge-small, local"]
    API --> R["Reranker<br/>cross-encoder, local"]
    API --> G["Gemini API"]
    API --> DB[("Postgres + pgvector<br/>chunks, cache, logs")]
```

One database holds the vectors, the full-text index, the cache and the logs.

## Ingestion

```mermaid
flowchart TD
    A["HTML documentation page"] --> B["Convert to Markdown"]
    B --> C["Split by headings"]
    C --> D["Pack into chunks<br/>up to 450 tokens"]
    D --> E["Add heading path and hash"]
    E --> F{"Already stored?"}
    F -->|"yes"| G["Keep"]
    F -->|"no"| H["Embed and insert"]
    E --> I["Delete chunks no longer on the page"]
```

- Code blocks and table rows are split only when a block is too big by itself.
- Chunks in the same section overlap by up to 50 tokens of prose.
- Tokens are counted with the embedding model's own tokenizer.
- Ingesting the same page twice adds nothing.

## Answering a question

```mermaid
flowchart TD
    Q["Question"] --> EM["Embed"]
    EM --> C{"Similar question cached?"}
    C -->|"yes"| OUT["Return answer"]
    C -->|"no"| V["Meaning search<br/>pgvector HNSW, top 20"]
    C -->|"no"| W["Word search<br/>full-text GIN, top 20"]
    V --> M["Reciprocal Rank Fusion"]
    W --> M
    M --> RR["Rerank 20, keep 5"]
    RR --> T{"Best score at least 0.001?"}
    T -->|"no"| NO["Refuse"]
    T -->|"yes"| LLM["Gemini answers from the 5 chunks"]
    LLM --> S{"Answer in the sources?"}
    S -->|"no"| NO
    S -->|"yes"| OK["Answer with citations,<br/>save to cache"]
    OK --> OUT
    NO --> OUT
```

Every request is logged with time per stage, tokens and estimated cost.

A cached answer is reused only if the questions are very similar **and** share the
same flags, numbers and words such as "include" or "exclude". The cache is ignored
after the documents, models, prompt or threshold change, and expires in 24 hours.

## Example

Question: *how do I leave a table out of a dump?*

> To leave a table out of a dump, you can use the following options:
>
> - `-T pattern` or `--exclude-table=pattern` to exclude any tables matching the pattern [1].
> - `--exclude-table-and-children=pattern` to exclude the table matching the pattern as
>   well as any partitions or inheritance child tables [3].

The response also lists each cited source with its page and heading path. An
off-topic question gets: *I couldn't find that in the documentation I have.*

## Design decisions

| Choice | Reason | Trade-off |
|---|---|---|
| One Postgres for everything | nothing to keep in sync | search shares resources with logging and cache |
| `english` and `simple` text search | word variations and exact words | larger index |
| Rank fusion, not score mixing | the two scores are on different scales | ignores how strong a match was |
| Rerank only 20 candidates | the cross-encoder is slow | cannot recover a chunk the searches missed |
| Plain HTTP to Gemini | every part of the request is visible | retries are written by hand |

## Evaluation

80 questions over 15 documentation pages, 70 of them answerable.

| Method | hit@1 | hit@5 | MRR | hit@1, flags (44) | hit@1, everyday wording (26) |
|---|---|---|---|---|---|
| Word search | 64% | 84% | 0.72 | 82% | 35% |
| Meaning search | 86% | 96% | 0.90 | 93% | 73% |
| Hybrid (RRF) | 79% | 91% | 0.84 | 93% | 54% |
| Hybrid + reranker | 77% | 93% | 0.83 | 91% | 54% |

Meaning search alone did better than the full hybrid pipeline on this set. The
reasons and the limits of these numbers are in
[docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md).

## Performance

Single requests on a Windows laptop. These are not benchmarks.

| Request | Total | Rerank | Gemini | Database search | Estimated cost |
|---|---|---|---|---|---|
| Normal | 3.8 s | 2.2 s | 1.6 s | 26 ms | $0.0009 |
| Cache hit | 54-61 ms | - | - | - | $0 |
| First after startup | 25.7 s | 3.7 s | 1.5 s | 24 ms | $0.0009 |

The first request is slow mainly because the models are still loading. Cost is an
estimate at paid-tier prices.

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

## Project layout

```text
src/evalrag/
  ingestion/    Markdown conversion, chunking, embedding, storage
  retrieval/    hybrid search, rank fusion, reranker
  generation/   prompt, Gemini client, semantic cache
  telemetry/    query log and cost estimate
  pipeline.py   one question from start to finish
  main.py       API endpoints
sql/            database schema
eval/           test questions and scoring script
tests/          automated tests
docs/           failure analysis
```

## Limitations

- There is no authentication, and the database password is for local use only.
- Failed requests are not logged.
- Citations are not checked against what the source actually says.
- The cache's guard against opposite questions is a simple word list.
