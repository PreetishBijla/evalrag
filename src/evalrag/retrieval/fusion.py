"""Reciprocal Rank Fusion: merge ranked lists using only positions."""


def rrf(rankings: list[list], k: int = 60) -> list:
    """Merge ranked lists of chunk ids into one list, best first."""
    scores: dict = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            # Higher in a list means more points. k softens the lead of 1st place.
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (k + position)
    return sorted(scores, key=scores.get, reverse=True)
