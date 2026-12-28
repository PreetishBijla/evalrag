from evalrag.generation.cache import signature
from evalrag.telemetry.query_log import estimate_cost


def test_lookalike_questions_differ():
    assert signature("How do I include a table?") != signature("How do I exclude a table?")
    assert signature("what does -t do") != signature("what does -T do")


def test_rewording_matches():
    assert signature("How do I exclude a table?") == signature("how can I exclude one table")


def test_cost():
    assert round(estimate_cost(1_000_000, 1_000_000), 2) == 2.80
