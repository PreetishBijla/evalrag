from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from evalrag.db import create_pool
from evalrag.generation.gemini import GenerationError, generate
from evalrag.ingestion.embedder import embed_passages, embed_query
from evalrag.ingestion.store import ingest_document
from evalrag.ingestion.tokens import count_tokens
from evalrag.pipeline import ask as run_ask
from evalrag.retrieval.reranker import rerank_scores
from evalrag.retrieval.search import hybrid_search


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = create_pool()
    await pool.open(wait=True)  # fail at startup, not on the first request
    app.state.pool = pool
    try:
        yield
    finally:
        await pool.close()


class UTF8JSONResponse(JSONResponse):
    # Windows PowerShell 5.1 misreads UTF-8 unless the header names it.
    media_type = "application/json; charset=utf-8"


app = FastAPI(title="EvalRAG", lifespan=lifespan, default_response_class=UTF8JSONResponse)


class IngestRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    source_path: str = Field(min_length=1)
    content: str = Field(min_length=1)


class SearchRequest(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=5, ge=1, le=20)


class AskRequest(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)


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


@app.post("/search")
async def search(body: SearchRequest, request: Request):
    return await hybrid_search(
        request.app.state.pool, body.query, embed_query, body.limit, rerank=rerank_scores
    )


@app.post("/ask")
async def ask(body: AskRequest, request: Request):
    try:
        return await run_ask(
            request.app.state.pool, body.question, embed_query, rerank_scores, generate
        )
    except GenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
