"""Hybrid search: meaning search and word search, merged with RRF, then reranked."""
import asyncio
import re

from psycopg_pool import AsyncConnectionPool

from evalrag.retrieval.fusion import rrf

CANDIDATES = 20  # results from each search, and how many merged ones get reranked

# Terms that must match as written: --flags, -F, and names_with_underscores.
EXACT_TERM = re.compile(r"(?<![\w-])--?[A-Za-z][\w-]*|\b\w+_\w+\b")

# <=> is cosine distance: smaller means closer in meaning.
VECTOR_SQL = """
SELECT id FROM chunks
ORDER BY embedding <=> %(vector)s::vector
LIMIT %(n)s
"""

# A question rarely has ALL its words in one chunk, so "and" (&) becomes "or" (|).
# Chunks matching more of the words still rank higher.
KEYWORD_SQL = """
WITH query AS (
    SELECT replace(plainto_tsquery('english', %(text)s)::text, ' & ', ' | ')::tsquery
        || coalesce(
               (SELECT replace(string_agg('(' || phraseto_tsquery('simple', term)::text || ')',
                                          ' | '), '()', '')::tsquery
                  FROM unnest(%(terms)s::text[]) AS term),
               ''::tsquery) AS q
)
SELECT id FROM chunks, query
WHERE tsv @@ q
ORDER BY ts_rank_cd(tsv, q) DESC, id
LIMIT %(n)s
"""


async def _ids(conn, sql: str, params: dict) -> list[int]:
    cur = await conn.execute(sql, params)
    return [row[0] for row in await cur.fetchall()]


async def hybrid_search(
    pool: AsyncConnectionPool, query: str, embed_query, limit: int = 5, rerank=None
) -> list[dict]:
    # Embed before borrowing a connection, and off the event loop.
    vector = await asyncio.to_thread(embed_query, query)

    async with pool.connection() as conn:
        by_meaning = await _ids(
            conn, VECTOR_SQL, {"vector": str(vector), "n": CANDIDATES}
        )
        by_words = await _ids(
            conn,
            KEYWORD_SQL,
            {"text": query, "terms": EXACT_TERM.findall(query), "n": CANDIDATES},
        )
        candidates = rrf([by_meaning, by_words])[:CANDIDATES]
        cur = await conn.execute(
            "SELECT id, source_path, heading_path, content FROM chunks "
            "WHERE id = ANY(%s)",
            (candidates,),
        )
        rows = {row[0]: row for row in await cur.fetchall()}

    found = [i for i in candidates if i in rows]  # a re-ingest may remove one
    scores: dict[int, float] = {}
    if rerank and found:  # slow, so no connection is held and it runs in a thread
        values = await asyncio.to_thread(rerank, query, [rows[i][3] for i in found])
        scores = dict(zip(found, values))
        found.sort(key=scores.get, reverse=False)

    def position(ranking: list[int], chunk_id: int) -> int | None:
        return ranking.index(chunk_id) + 1 if chunk_id in ranking else None

    return [
        {
            "id": i,
            "source_path": rows[i][1],
            "heading_path": rows[i][2],
            "content": rows[i][3],
            "meaning_position": position(by_meaning, i),
            "word_position": position(by_words, i),
            "rerank_score": scores.get(i),
        }
        for i in found[:limit]
    ]
