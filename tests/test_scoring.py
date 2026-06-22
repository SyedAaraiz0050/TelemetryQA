import pandas as pd
from src.scoring import calculate_readiness_score


def test_scoring_is_bounded_and_high_is_more_costly():
    low = calculate_readiness_score(pd.DataFrame({"severity": ["Low"]}))
    high = calculate_readiness_score(pd.DataFrame({"severity": ["High"] * 20}))
    assert low["score"] > high["score"] >= 0
    assert low["status"] == "Ready"
