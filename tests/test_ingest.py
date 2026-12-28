import asyncio
import sys

from evalrag.db import create_pool
from evalrag.ingestion.store import build_chunks, ingest_document

SOURCE = "test/ingest.md"


def words(text: str) -> int:
    return len(text.split())


def fake_embed(texts):
    return [[1.0] + [0.0] * 383 for _ in texts]


def test_heading_path_is_part_of_content():
    [chunk] = build_chunks("# Backup\n## pg_dump\nExports a database.", words)
    assert chunk.content == "Backup > pg_dump\n\nExports a database."


def test_reingest_is_idempotent_and_removes_old_chunks():
    async def scenario():
        pool = create_pool()
        await pool.open(wait=True)
        try:
            async def run(doc):
                return await ingest_document(pool, SOURCE, doc, fake_embed, words)

            async with pool.connection() as conn:
                await conn.execute("DELETE FROM chunks WHERE source_path = %s", (SOURCE,))
            first = await run("# A\none\n# B\ntwo")
            again = await run("# A\none\n# B\ntwo")
            edited = await run("# A\none\n# B\nchanged")
            async with pool.connection() as conn:
                await conn.execute("DELETE FROM chunks WHERE source_path = %s", (SOURCE,))
            return first, again, edited
        finally:
            await pool.close()

    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    first, again, edited = asyncio.run(scenario(), loop_factory=factory)
    assert first == {"inserted": 2, "deleted": 0, "unchanged": 0}
    assert again == {"inserted": 0, "deleted": 0, "unchanged": 2}
    assert edited == {"inserted": 1, "deleted": 1, "unchanged": 1}
