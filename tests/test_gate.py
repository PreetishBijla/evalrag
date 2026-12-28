import importlib.util
import sys
from pathlib import Path

EVAL = Path(__file__).parents[1] / "eval"


def load_gate():
    sys.path.insert(0, str(EVAL))  # gate.py imports run_retrieval from its own folder
    spec = importlib.util.spec_from_file_location("gate", EVAL / "gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_gate_flags_a_drop_and_accepts_the_baseline():
    gate = load_gate()
    perfect = {"hit@1": 1.0, "hit@5": 1.0, "mrr": 1.0}
    baseline = {"tolerance": 0.03, "meaning": perfect, "rerank": perfect}
    good = [{"type": "flag", "rank": {"meaning": 1, "rerank": 1}}]
    bad = [{"type": "flag", "rank": {"meaning": 1, "rerank": None}}]
    assert gate.failures(good, baseline) == []
    assert len(gate.failures(bad, baseline)) == 3
