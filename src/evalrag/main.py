from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field

from evalrag.db import create_pool
from evalrag.ingestion.embedder import embed_passages
from evalrag.ingestion.store import ingest_document
from evalrag.ingestion.tokens import count_tokens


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


class IngestRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    source_path: str = Field(min_length=1)
    content: str = Field(min_length=1)


@app.get("/health")
async def health(request: Request):
    async with request.app.state.pool.connection() as conn:
        cur = await conn.execute("SELECT 1")
        await cur.fetchone()
    return {"status": "ok"}


@app.post("/ingest")
async def ingest(body: IngestRequest, request: Request):
    return await ingest_document(
        request.app.state.pool, body.source_path, body.content, embed_passages, count_tokens
    )
