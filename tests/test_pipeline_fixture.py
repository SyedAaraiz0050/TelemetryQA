from pathlib import Path

from src.anomaly_detection import detect_anomalies
from src.data_loader import load_telemetry_csv
from src.quality_checks import run_quality_checks
from src.scoring import calculate_readiness_score


def test_real_style_fixture_loads_and_runs_the_pipeline():
    fixture = Path(__file__).parent / "fixtures" / "metropt_small.csv"
    df = load_telemetry_csv(fixture)
    issues = run_quality_checks(df, continuity_required=True)
    anomalies, summary = detect_anomalies(df, include_summary=True)
    score = calculate_readiness_score(issues, total_records=len(df))
    assert "raw_index" in df.columns and "timestamp" in df.columns
    assert {"DUPLICATE_TIMESTAMP", "COMMUNICATION_GAP", "INVALID_DIGITAL_STATE", "TYPE_COERCION_FAILURE"}.issubset(set(issues["issue_type"]))
    assert not summary.empty
    assert isinstance(score["score"], int)
    assert anomalies is not None
