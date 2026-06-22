"""Regenerate the committed TelemetryQA demonstration inputs and exports."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.anomaly_detection import detect_anomalies
from src.data_generator import generate_synthetic_metropt_telemetry
from src.data_loader import standardize_telemetry_df
from src.quality_checks import run_quality_checks
from src.reporting import generate_markdown_report
from src.scoring import calculate_readiness_score


def main() -> None:
    root = ROOT
    (root / "data").mkdir(exist_ok=True)
    (root / "exports").mkdir(exist_ok=True)
    telemetry, truth = generate_synthetic_metropt_telemetry()
    telemetry.to_csv(root / "data" / "sample_metropt_style_telemetry.csv", index=False)
    truth.to_csv(root / "data" / "ground_truth_issues.csv", index=False)
    cleaned = standardize_telemetry_df(telemetry).drop(columns=["raw_index"], errors="ignore")
    issues = run_quality_checks(cleaned)
    anomalies, anomaly_summary = detect_anomalies(cleaned, include_summary=True)
    score = calculate_readiness_score(issues, total_records=len(cleaned))
    cleaned.to_csv(root / "exports" / "cleaned_telemetry.csv", index=False)
    issues.to_csv(root / "exports" / "issue_report.csv", index=False)
    anomalies.to_csv(root / "exports" / "anomaly_report.csv", index=False)
    parameters = {"Analysis scope": "Synthetic one-day sample", "Isolation Forest contamination": "2.0%", "Explainable anomaly cap": "1,000 strongest candidates per signal/method", "Readiness score inputs": "Deterministic quality findings only"}
    (root / "exports" / "telemetry_qa_report.md").write_text(generate_markdown_report(cleaned, issues, anomalies, score, anomaly_summary, parameters), encoding="utf-8")


if __name__ == "__main__":
    main()
