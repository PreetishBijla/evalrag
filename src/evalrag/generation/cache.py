"""Semantic cache: reuse the answer to a question that means the same thing."""
import hashlib
import os
import re

from psycopg.types.json import Jsonb

from evalrag.generation.answer import MIN_SCORE, SYSTEM
from evalrag.generation.gemini import MODEL
from evalrag.retrieval.reranker import MODEL as RERANK_MODEL

# First guesses: tune the threshold in Phase 5.
THRESHOLD = float(os.getenv("CACHE_THRESHOLD", "0.97"))
TTL_HOURS = int(os.getenv("CACHE_TTL_HOURS", "24"))

# Embeddings barely notice these, but each can reverse or change the answer.
# Flags stay case-sensitive, because -t and -T are different options.
FLAG_OR_NAME = re.compile(r"(?<![\w-])--?[A-Za-z][\w-]*|\b\w+_\w+\b|\b\d+\b")
OPPOSITES = re.compile(
    r"\b(not|no|never|without|with|include|exclude|enable|disable|before|after|"
    r"only|except|dump|restore|create|drop|add|remove)(?:s|d|ed|ing)?\b|n['’]t\b",
    re.IGNORECASE,
)


def signature(question: str) -> list[str]:
    """What two questions must share before one can reuse the other's answer."""
    words = [m.group(0).lower() for m in OPPOSITES.finditer(question)]
    return sorted(set(FLAG_OR_NAME.findall(question)) | set(words))


async def config_hash(conn) -> str:
    """Changes when the models, prompt, threshold or documents change."""
    cur = await conn.execute("SELECT count(*), coalesce(max(id), 0) FROM chunks")
    count, newest = await cur.fetchone()
    parts = f"{MODEL}|{RERANK_MODEL}|{SYSTEM}|{MIN_SCORE}|{count}|{newest}"
    return hashlib.sha256(parts.encode()).hexdigest()


async def lookup(conn, question: str, vector: list[float], key: str):
    """Return (saved response or None, similarity of the nearest saved question)."""
    cur = await conn.execute(
        "SELECT query_text, response, 1 - (query_embedding <=> %(v)s::vector) "
        "FROM semantic_cache WHERE config_hash = %(key)s AND expires_at > now() "
        "ORDER BY query_embedding <=> %(v)s::vector LIMIT 5",
        {"v": str(vector), "key": key},
    )
    rows = await cur.fetchall()
    for text, response, similarity in rows:
        if similarity >= THRESHOLD and signature(text) == signature(question):
            return response, similarity
    return None, rows[0][2] if rows else None


async def store(conn, question: str, vector: list[float], key: str, response: dict) -> None:
    await conn.execute("DELETE FROM semantic_cache WHERE expires_at <= now()")
    await conn.execute(
        "INSERT INTO semantic_cache "
        "(query_text, query_embedding, response, config_hash, expires_at) "
        "VALUES (%s, %s::vector, %s, %s, now() + make_interval(hours => %s))",
        (question, str(vector), Jsonb(response), key, TTL_HOURS),
    )
