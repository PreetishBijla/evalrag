"""Fail if retrieval scores drop below the baseline.

Loads the fixed pages in eval/corpus, runs the evaluation and compares the result
with eval/baseline.json. Needs the database running.

    uv run python eval/gate.py
"""
import asyncio
import json
import sys
from pathlib import Path

import run_retrieval
from evalrag.db import create_pool
from evalrag.ingestion.embedder import embed_passages
from evalrag.ingestion.store import ingest_document
from evalrag.ingestion.tokens import count_tokens

HERE = Path(__file__).parent
DOCS = "https://www.postgresql.org/docs/17/"


def scores(ranks: list[int | None]) -> dict[str, float]:
    n = len(ranks)
    return {
        "hit@1": sum(r == 1 for r in ranks) / n,
        "hit@5": sum(r is not None for r in ranks) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
    }


def failures(results: list[dict], baseline: dict) -> list[str]:
    answerable = [i for i in results if i["type"] != "none"]
    problems = []
    for method in ("meaning", "rerank"):
        actual = scores([i["rank"][method] for i in answerable])
        for name, expected in baseline[method].items():
            if actual[name] < expected - baseline["tolerance"]:
                problems.append(f"{method} {name}: {actual[name]:.3f}, baseline {expected:.3f}")
    return problems


async def load_corpus() -> None:
    pool = create_pool()
    await pool.open(wait=True)
    try:
        for file in sorted((HERE / "corpus").glob("*.md")):
            await ingest_document(
                pool, f"{DOCS}{file.stem}.html", file.read_text(encoding="utf-8"),
                embed_passages, count_tokens,
            )
    finally:
        await pool.close()


async def main() -> None:
    await load_corpus()
    await run_retrieval.main()
    results = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    baseline = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))
    if problems := failures(results, baseline):
        print("\nREGRESSION:\n  " + "\n  ".join(problems))
        raise SystemExit(1)
    print("\nRetrieval gate passed.")


if __name__ == "__main__":
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(main(), loop_factory=factory)
