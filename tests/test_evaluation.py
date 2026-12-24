from app.services.evaluation_service import calculate_question_score


def test_question_score_calculation():
    scores = {"relevance": 4, "accuracy": 4, "clarity": 4, "depth": 3, "evidence": 5}
    assert calculate_question_score(scores) == 80.0


def test_zero_question_score():
    scores = {name: 0 for name in ("relevance", "accuracy", "clarity", "depth", "evidence")}
    assert calculate_question_score(scores) == 0
