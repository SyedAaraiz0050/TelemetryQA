from src.anomaly_detection import detect_anomalies
from src.data_generator import generate_synthetic_metropt_telemetry
from src.quality_checks import run_quality_checks


def test_core_pipeline_handles_a_60000_row_demo_dataset():
    df, _ = generate_synthetic_metropt_telemetry(periods=60_000)
    issues = run_quality_checks(df)
    anomalies = detect_anomalies(df, signals=["TP3"], include_isolation_forest=False)
    assert not issues.empty
    assert len(anomalies) <= 2_000
