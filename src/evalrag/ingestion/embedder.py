from functools import lru_cache


@lru_cache(maxsize=1)
def _model():
    # Imported here so that importing the app stays fast.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("BAAI/bge-small-en-v1.5")


def embed_passages(texts: list[str]) -> list[list[float]]:
    return _model().encode(texts, normalize_embeddings=True).tolist()


# bge models expect this instruction on questions, but not on stored passages.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def embed_query(text: str) -> list[float]:
    return embed_passages([QUERY_PREFIX + text])[0]
