"""Compare word, meaning, hybrid and reranked search on eval/questions.jsonl.

Run from the project root (Docker running, no server or API key needed):
    uv run python eval/run_retrieval.py
"""
import asyncio
import json
import sys
from pathlib import Path

from evalrag.db import create_pool
from evalrag.ingestion.embedder import embed_query
from evalrag.retrieval.reranker import rerank_scores
from evalrag.retrieval.search import (
    CANDIDATES, EXACT_TERM, KEYWORD_SQL, VECTOR_SQL, hybrid_search,
)

HERE = Path(__file__).parent
TOP = 5
METHODS = ["word", "meaning", "hybrid", "rerank"]


def page(url: str) -> str:
    return url.rsplit("/", 1)[-1].removesuffix(".html")


async def single_search(pool, sql: str, params: dict) -> list[str]:
    """Run one search on its own and return the page of each of its top chunks."""
    async with pool.connection() as conn:
        cur = await conn.execute(sql, params)
        ids = [row[0] for row in await cur.fetchall()][:TOP]
        cur = await conn.execute(
            "SELECT id, source_path FROM chunks WHERE id = ANY(%s)", (ids,)
        )
        paths = dict(await cur.fetchall())
    return [page(paths[i]) for i in ids]


def first_hit(found: list[str], expected: list[str]) -> int | None:
    """Position (from 1) of the first result from an expected page."""
    return next((n for n, p in enumerate(found, 1) if p in expected), None)


def summarise(ranks: list[int | None]) -> str:
    n = len(ranks)
    hit1 = sum(r == 1 for r in ranks) / n
    hit5 = sum(r is not None for r in ranks) / n
    mrr = sum(1 / r for r in ranks if r) / n
    return f"{hit1:6.0%} {hit5:6.0%} {mrr:6.2f}"


async def main() -> None:
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines if line.strip()]
    pool = create_pool()
    await pool.open(wait=True)
    try:
        for item in questions:
            q = item["question"]
            found = {
                "word": await single_search(pool, KEYWORD_SQL, {
                    "text": q, "terms": EXACT_TERM.findall(q), "n": CANDIDATES}),
                "meaning": await single_search(pool, VECTOR_SQL, {
                    "vector": str(embed_query(q)), "n": CANDIDATES}),
            }
            for name, reranker in (("hybrid", None), ("rerank", rerank_scores)):
                results = await hybrid_search(pool, q, embed_query, TOP, rerank=reranker)
                found[name] = [page(r["source_path"]) for r in results]
                if reranker:
                    item["best_score"] = results[0]["rerank_score"] if results else 0.0
            item["found"] = found
            item["rank"] = {m: first_hit(found[m], item["pages"]) for m in METHODS}
    finally:
        await pool.close()

    answerable = [i for i in questions if i["type"] != "none"]
    for kind in ("all", "flag", "concept"):
        group = [i for i in answerable if kind in ("all", i["type"])]
        print(f"\n{kind} ({len(group)} questions)\n{'':9} hit@1  hit@5    MRR")
        for method in METHODS:
            print(f"{method:9}{summarise([i['rank'][method] for i in group])}")

    print("\nMisses after reranking (no expected page in the top 5):")
    for i in answerable:
        if i["rank"]["rerank"] is None:
            print(f"  {i['question']}  ->  got {i['found']['rerank'][:3]}")

    print("\nBest rerank score, to choose the refusal threshold:")
    print("  lowest answerable:")
    for i in sorted(answerable, key=lambda i: i["best_score"])[:5]:
        print(f"    {i['best_score']:.6f}  {i['question']}")
    print("  no answer in the documents:")
    for i in questions:
        if i["type"] == "none":
            print(f"    {i['best_score']:.6f}  {i['question']}")

    (HERE / "results.json").write_text(json.dumps(questions, indent=2), encoding="utf-8")


if __name__ == "__main__":
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(main(), loop_factory=factory)
