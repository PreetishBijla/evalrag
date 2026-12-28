import asyncio
import sys

from evalrag.db import create_pool
from evalrag.ingestion.store import ingest_document
from evalrag.retrieval.search import hybrid_search

SOURCE = "test/search.md"
VECTOR = [1.0] + [0.0] * 383


def test_both_searches_find_the_chunk():
    async def scenario():
        pool = create_pool()
        await pool.open(wait=True)
        try:
            await ingest_document(
                pool, SOURCE, "# Zzqx\nUse --zzqxopt with care.",
                lambda texts: [VECTOR for _ in texts], lambda s: len(s.split()),
            )
            # A whole question, to check that not every word has to match.
            return await hybrid_search(
                pool, "what does --zzqxopt do to my wombats?", lambda q: VECTOR
            )
        finally:
            async with pool.connection() as conn:
                await conn.execute("DELETE FROM chunks WHERE source_path = %s", (SOURCE,))
            await pool.close()

    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    results = asyncio.run(scenario(), loop_factory=factory)
    assert results[0]["source_path"] == SOURCE
    assert results[0]["word_position"] == 1
    assert results[0]["meaning_position"] == 1
