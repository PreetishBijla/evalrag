import asyncio
import hashlib
from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from evalrag.ingestion.chunker import split_sections
from evalrag.ingestion.packer import Counter, pack_section

MODEL_LIMIT = 510  # 512 minus the two special tokens


@dataclass
class Chunk:
    heading_path: list[str]
    content: str
    content_hash: str
    token_count: int


def build_chunks(markdown: str, count: Counter) -> list[Chunk]:
    chunks: dict[str, Chunk] = {}  # keyed by hash, so repeats are stored once
    for path, text in split_sections(markdown):
        header = " > ".join(path)
        room = max(50, min(450, MODEL_LIMIT - count(header)))
        for piece in pack_section(text, count, max_tokens=room):
            content = f"{header}\n\n{piece}" if header else piece
            digest = hashlib.sha256(content.encode()).hexdigest()
            chunks.setdefault(digest, Chunk(path, content, digest, count(content)))
    return list(chunks.values())


async def _saved_hashes(conn, source_path: str) -> set[str]:
    cur = await conn.execute(
        "SELECT content_hash FROM chunks WHERE source_path = %s", (source_path,)
    )
    return {row[0] for row in await cur.fetchall()}


async def ingest_document(
    pool: AsyncConnectionPool, source_path: str, markdown: str, embed, count: Counter
) -> dict[str, int]:
    # Chunking and embedding are CPU work, so they run off the event loop.
    chunks = await asyncio.to_thread(build_chunks, markdown, count)
    wanted = {c.content_hash for c in chunks}
    vectors: dict[str, list[float]] = {}

    while True:
        async with pool.connection() as conn:
            saved = await _saved_hashes(conn, source_path)
        new = [c for c in chunks if c.content_hash not in saved | vectors.keys()]
        if new:  # no connection is held while the model runs
            result = await asyncio.to_thread(embed, [c.content for c in new])
            vectors.update(zip((c.content_hash for c in new), result))

        async with pool.connection() as conn, conn.transaction():
            # One writer per document at a time; released at commit.
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))", (source_path,)
            )
            saved = await _saved_hashes(conn, source_path)
            if wanted - saved - vectors.keys():
                continue  # another ingest removed a chunk meanwhile: go again

            cur = await conn.execute(
                "DELETE FROM chunks WHERE source_path = %s "
                "AND NOT (content_hash = ANY(%s::text[]))",
                (source_path, list(wanted)),
            )
            deleted = cur.rowcount
            inserted = 0
            for index, c in enumerate(chunks):
                if c.content_hash in saved:
                    await conn.execute(
                        "UPDATE chunks SET chunk_index = %s "
                        "WHERE source_path = %s AND content_hash = %s",
                        (index, source_path, c.content_hash),
                    )
                    continue
                await conn.execute(
                    "INSERT INTO chunks (source_path, heading_path, chunk_index, "
                    "content, content_hash, token_count, embedding) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                    (source_path, c.heading_path, index, c.content, c.content_hash,
                     c.token_count, str(vectors[c.content_hash])),
                )
                inserted += 1
        return {"inserted": inserted, "deleted": deleted, "unchanged": len(chunks) - inserted}
