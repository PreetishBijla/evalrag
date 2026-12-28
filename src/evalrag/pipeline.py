"""One question from start to finish: cache, search, answer, log."""
import asyncio
import logging
import time

import psycopg

from evalrag.generation import cache
from evalrag.generation.answer import answer_question
from evalrag.retrieval.search import hybrid_search
from evalrag.telemetry.query_log import estimate_cost, write_log

log = logging.getLogger(__name__)


def ms_since(start: float) -> float:
    return (time.perf_counter() - start) * 1000


async def ask(pool, question: str, embed_query, rerank, generate) -> dict:
    start = time.perf_counter()
    timings = {"retrieve_ms": None, "rerank_ms": None, "llm_ms": None}

    vector = await asyncio.to_thread(embed_query, question)
    timings["embed_ms"] = ms_since(start)

    async with pool.connection() as conn:
        key = await cache.config_hash(conn)
        saved, similarity = await cache.lookup(conn, question, vector, key)

    def timed_rerank(query, texts):
        began = time.perf_counter()
        scores = rerank(query, texts)
        timings["rerank_ms"] = ms_since(began)
        return scores

    def timed_generate(system, prompt):
        began = time.perf_counter()
        reply = generate(system, prompt)
        timings["llm_ms"] = ms_since(began)
        return reply

    async def search(text):
        began = time.perf_counter()
        chunks = await hybrid_search(pool, text, lambda _: vector, rerank=timed_rerank)
        timings["retrieve_ms"] = ms_since(began) - (timings["rerank_ms"] or 0)
        return chunks

    if saved:
        result = {**saved, "prompt_tokens": 0, "completion_tokens": 0}
    else:
        result = await answer_question(question, search, timed_generate)
    result["cached"] = saved is not None
    result["cache_similarity"] = similarity

    row = {
        **timings,
        "query_text": question,
        "cache_hit": result["cached"],
        "total_ms": ms_since(start),
        "prompt_tokens": result["prompt_tokens"],
        "completion_tokens": result["completion_tokens"],
        "cost": estimate_cost(result["prompt_tokens"], result["completion_tokens"]),
    }
    # A problem saving the cache or log must not lose an answer we already have.
    try:
        async with pool.connection() as conn:
            if not result["cached"] and not result["refused"]:
                await cache.store(conn, question, vector, key, result)
            await write_log(conn, row)
    except psycopg.Error:
        log.exception("could not save the cache entry or query log")
    return result
