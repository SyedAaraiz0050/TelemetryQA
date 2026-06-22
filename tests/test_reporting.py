from src.data_generator import generate_synthetic_metropt_telemetry
from src.quality_checks import run_quality_checks
from src.reporting import generate_markdown_report
from src.scoring import calculate_readiness_score


def test_report_contains_required_sections():
    df, _ = generate_synthetic_metropt_telemetry(periods=400)
    issues = run_quality_checks(df)
    report = generate_markdown_report(df, issues, issues.iloc[0:0], calculate_readiness_score(issues))
    for section in ["Readiness Score", "Signal-Level Observations", "Recommended Engineering Actions", "Limitations"]:
        assert section in report
