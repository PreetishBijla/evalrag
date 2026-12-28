import os

from psycopg_pool import AsyncConnectionPool

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://evalrag:evalrag@127.0.0.1:5433/evalrag"
)


def create_pool() -> AsyncConnectionPool:
    # open=False: the pool must be opened inside a running event loop (see lifespan).
    return AsyncConnectionPool(
        DATABASE_URL, min_size=1, max_size=10, timeout=5, open=False
    )
