import psycopg
import pytest

from evalrag.db import DATABASE_URL


@pytest.fixture(scope="module")
def conn():
    with psycopg.connect(DATABASE_URL, autocommit=True) as c:
        yield c


def test_tables_exist(conn):
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
    assert {"chunks", "semantic_cache", "query_logs"} <= {r[0] for r in rows}


def test_pgvector_version(conn):
    (v,) = conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname='vector'"
    ).fetchone()
    assert tuple(map(int, v.split("."))) >= (0, 8, 7)


def test_tsv_is_generated(conn):
    row = conn.execute(
        "SELECT is_generated FROM information_schema.columns "
        "WHERE table_name='chunks' AND column_name='tsv'"
    ).fetchone()
    assert row == ("ALWAYS",)


def test_search_indexes(conn):
    rows = conn.execute("SELECT indexdef FROM pg_indexes WHERE tablename='chunks'")
    defs = " ".join(r[0] for r in rows)
    assert "USING hnsw" in defs and "vector_cosine_ops" in defs
    assert "USING gin (tsv)" in defs
