from app.evaluation import run


def test_golden_set_meets_acceptance_targets():
    m = run()
    assert m["answer_accuracy"] >= 0.9
    assert m["citation_validity"] >= 0.9
    assert m["abstention_accuracy"] == 1.0
