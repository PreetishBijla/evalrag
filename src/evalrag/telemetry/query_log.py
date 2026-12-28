"""Record what each question cost in time and money."""
import os

# US dollars per million tokens for gemini-3.5-flash-lite (paid tier, Dec 2026).
# The free tier costs nothing: this estimates what the same call would cost.
INPUT_PRICE = float(os.getenv("INPUT_USD_PER_MILLION", "0.30"))
OUTPUT_PRICE = float(os.getenv("OUTPUT_USD_PER_MILLION", "2.50"))


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return (prompt_tokens * INPUT_PRICE + completion_tokens * OUTPUT_PRICE) / 1_000_000


async def write_log(conn, row: dict) -> None:
    await conn.execute(
        "INSERT INTO query_logs (query_text, cache_hit, embed_ms, retrieve_ms, rerank_ms, "
        "llm_ms, total_ms, prompt_tokens, completion_tokens, estimated_cost_usd) "
        "VALUES (%(query_text)s, %(cache_hit)s, %(embed_ms)s, %(retrieve_ms)s, "
        "%(rerank_ms)s, %(llm_ms)s, %(total_ms)s, %(prompt_tokens)s, "
        "%(completion_tokens)s, %(cost)s)",
        row,
    )
