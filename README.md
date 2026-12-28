# EvalRAG

[![CI](https://github.com/PreetishBijla/evalrag/actions/workflows/ci.yml/badge.svg)](https://github.com/PreetishBijla/evalrag/actions/workflows/ci.yml)

A Retrieval-Augmented Generation (RAG) backend that answers questions about PostgreSQL from its documentation, written in plain Python without LangChain or LlamaIndex.

It is a learning project, not a production service. See [Limitations](#limitations).

## Features

- Ask a question and get an answer with citations, or a refusal
- Structure-aware chunking that keeps heading paths, code blocks and tables
- Safe re-ingestion: unchanged chunks are skipped and outdated ones deleted
- Meaning search (pgvector) and word search (full-text), merged with Reciprocal Rank Fusion
- Local embedding and reranking models that run on a CPU
- Semantic cache with a guard against look-alike questions
- A log of time per stage, tokens and estimated cost for each question
- An 80-question evaluation, and a CI job that fails when retrieval scores drop

On the evaluation set, meaning search alone did best (86% hit@1, 96% hit@5). The full hybrid and reranking pipeline scored lower (77% and 93%). See [Evaluation](#evaluation).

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

## Getting started

You need Docker, [uv](https://docs.astral.sh/uv/) and a [Gemini API key](https://aistudio.google.com/apikey). The commands are for PowerShell.

```powershell
docker compose up -d --wait    # Postgres with pgvector
uv sync
$env:GEMINI_API_KEY = "your-key"
uv run python -m evalrag       # API on port 8000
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

## Testing

```powershell
uv run pytest                        # tests, needs the database running
uv run python eval/run_retrieval.py  # retrieval scores for the loaded documents
uv run python eval/gate.py           # loads eval/corpus and compares with the baseline
```

GitHub Actions runs the tests and the gate on every push and pull request. The gate fails if hit@1, hit@5 or MRR, for meaning search or for the reranked pipeline, falls more than 0.03 below [eval/baseline.json](eval/baseline.json).

To check the gate, the reranker's sort order was broken on purpose. CI failed: reranked hit@1 fell from 77% to 27%. The unit tests failed too.

## Evaluation

80 questions over 15 documentation pages, 70 of them answerable.

| Method | hit@1 | hit@5 | MRR | hit@1, flags (44) | hit@1, everyday wording (26) |
|---|---|---|---|---|---|
| Word search | 64% | 84% | 0.72 | 82% | 35% |
| Meaning search | 86% | 96% | 0.90 | 93% | 73% |
| Hybrid (RRF) | 79% | 91% | 0.84 | 93% | 54% |
| Hybrid + reranker | 77% | 93% | 0.83 | 91% | 54% |

A result counts as correct if it comes from a right page, even if that chunk does not contain the answer. Most questions were written by an AI assistant with the documentation in view, and some were spot-checked by hand. The reasons and limits are in [docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md).

## Performance

Single requests on a Windows laptop. These are not benchmarks.

| Request | Total | Rerank | Gemini | Database search | Estimated cost |
|---|---|---|---|---|---|
| Normal | 3.8 s | 2.2 s | 1.6 s | 26 ms | $0.0009 |
| Cache hit | 54-61 ms | - | - | - | $0 |
| First after startup | 25.7 s | 3.7 s | 1.5 s | 24 ms | $0.0009 |

The first request is slow mainly because the models are still loading. Cost is an
estimate at paid-tier prices.

## Design decisions

The alternatives and costs behind each choice are in the [design notes](docs/DESIGN.md).

- **One Postgres for everything.** Chunks, both search indexes, the cache and the logs stay in one place.
- **Ranks are merged, not scores.** The two searches score on different scales.
- **Only 20 candidates are reranked,** because the cross-encoder is slow on a CPU.
- **Two refusal checks.** A very low rerank score skips the model call, and the model can also say the sources do not answer.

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
eval/           questions, fixed corpus, scoring script and CI gate
tests/          automated tests
docs/           design notes and failure analysis
```

## Limitations

- Hybrid search and reranking did not beat meaning search on the evaluation set
- The rerank score is a weak refusal signal
- Answer quality has not been measured, and citations are not checked against what the source says
- The cache threshold has not been tuned, and its guard is a simple word list
- The end of a long chunk can be cut off in the reranker
- Failed requests are not logged
- No authentication, and the database password is for local use only

## License

MIT. The pages in `eval/corpus` are from the PostgreSQL documentation, under the [PostgreSQL License](eval/corpus/NOTICE).
