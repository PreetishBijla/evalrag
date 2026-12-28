from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from evalrag.db import create_pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = create_pool()
    await pool.open(wait=True)  # fail at startup, not on the first request
    app.state.pool = pool
    try:
        yield
    finally:
        await pool.close()


app = FastAPI(title="EvalRAG", lifespan=lifespan)


@app.get("/health")
async def health(request: Request):
    async with request.app.state.pool.connection() as conn:
        cur = await conn.execute("SELECT 1")
        await cur.fetchone()
    return {"status": "ok"}
