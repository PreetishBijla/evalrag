import asyncio
import sys

from evalrag.db import create_pool
from evalrag.generation.gemini import Generation
from evalrag.ingestion.store import ingest_document
from evalrag.pipeline import ask

SOURCE = "test/pipeline.md"
VECTOR = [0.0] * 383 + [1.0]


def test_second_ask_is_cached_and_both_are_logged():
    calls = []

    def fake_generate(system, prompt):
        calls.append(prompt)
        return Generation("Yes [1].", 100, 10)

    async def scenario():
        pool = create_pool()
        await pool.open(wait=True)

        async def cleanup():
            async with pool.connection() as conn:
                await conn.execute("DELETE FROM chunks WHERE source_path = %s", (SOURCE,))
                for table in ("semantic_cache", "query_logs"):
                    await conn.execute(f"DELETE FROM {table} WHERE query_text LIKE 'zzqxcache%%'")

        try:
            await cleanup()
            await ingest_document(
                pool, SOURCE, "# Zzqx\nzzqxcache text",
                lambda texts: [VECTOR for _ in texts], lambda s: len(s.split()),
            )

            async def run(question):
                return await ask(
                    pool, question, lambda q: VECTOR,
                    lambda q, texts: [0.9] * len(texts), fake_generate,
                )

            results = [await run(q) for q in ("zzqxcache -t", "zzqxcache -t", "zzqxcache -T")]
            async with pool.connection() as conn:
                cur = await conn.execute(
                    "SELECT cache_hit, llm_ms IS NULL FROM query_logs "
                    "WHERE query_text LIKE 'zzqxcache%' ORDER BY id"
                )
                logs = await cur.fetchall()
            return results, logs
        finally:
            await cleanup()
            await pool.close()

    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    results, logs = asyncio.run(scenario(), loop_factory=factory)
    assert [r["cached"] for r in results] == [False, True, False]
    assert len(calls) == 2  # -t was reused, -T was not
    assert logs == [(False, False), (True, True), (False, False)]
