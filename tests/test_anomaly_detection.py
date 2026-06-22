from src.anomaly_detection import isolation_forest_anomalies, rolling_median_anomalies, robust_z_score_anomalies
from src.data_generator import generate_synthetic_metropt_telemetry
import pandas as pd


def test_anomaly_methods_return_standardized_frames():
    df, _ = generate_synthetic_metropt_telemetry(periods=600)
    for method in [robust_z_score_anomalies, rolling_median_anomalies, isolation_forest_anomalies]:
        result = method(df)
        assert {"timestamp", "signal", "method", "anomaly_score", "severity", "description"}.issubset(result.columns)


def test_explainable_anomaly_output_can_be_capped_for_large_logs():
    df = pd.DataFrame({"timestamp": pd.date_range("2020-01-01", periods=100, freq="10s"), "TP2": list(range(100))})
    assert len(robust_z_score_anomalies(df, ["TP2"], max_candidates_per_signal=1)) <= 1
