from evalrag.retrieval.fusion import rrf


def test_agreement_beats_a_single_first_place():
    assert rrf([["A", "B", "D"], ["B", "C", "A"]]) == ["B", "A", "C", "D"]


def test_one_empty_list():
    assert rrf([["A", "B"], []]) == ["A", "B"]
