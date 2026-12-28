from functools import lru_cache


@lru_cache(maxsize=1)
def _model():
    # Imported here so that importing the app stays fast.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("BAAI/bge-small-en-v1.5")


def embed_passages(texts: list[str]) -> list[list[float]]:
    return _model().encode(texts, normalize_embeddings=True).tolist()
