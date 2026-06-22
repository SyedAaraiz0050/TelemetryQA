import pandas as pd
from src.data_generator import generate_synthetic_metropt_telemetry
from src.quality_checks import run_quality_checks


def test_generated_data_surfaces_required_quality_findings():
    df, _ = generate_synthetic_metropt_telemetry(periods=700)
    issues = run_quality_checks(df)
    found = set(issues.issue_type)
    assert {"MISSING_TIMESTAMP", "DUPLICATE_TIMESTAMP", "MISSING_ANALOG_READING", "OUT_OF_RANGE", "INVALID_DIGITAL_STATE"}.issubset(found)


def test_gap_is_detected():
    df, _ = generate_synthetic_metropt_telemetry(periods=400)
    df = df.drop(df.index[100:130])
    assert "TIMESTAMP_DISCONTINUITY" in set(run_quality_checks(df).issue_type)
    assert "COMMUNICATION_GAP" in set(run_quality_checks(df, continuity_required=True).issue_type)
