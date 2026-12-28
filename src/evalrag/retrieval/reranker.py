"""Rerank candidates with a cross-encoder.

The embedding model reads the question and a chunk separately. A cross-encoder
reads them together, so it judges relevance better but is too slow to run on
every chunk. That is why it only sees the best candidates from hybrid search.

Limit: question plus chunk share 512 tokens, so the end of a long chunk can be
cut off here.
"""
from functools import lru_cache

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"  # small enough for a CPU


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(MODEL)


def rerank_scores(query: str, texts: list[str]) -> list[float]:
    """One score per text, from 0 (irrelevant) to 1. Not a probability of being right."""
    from torch.nn import Sigmoid

    pairs = [(query, text) for text in texts]
    return _model().predict(pairs, activation_fn=Sigmoid()).tolist()
