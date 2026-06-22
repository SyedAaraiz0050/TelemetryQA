from src.data_generator import generate_synthetic_metropt_telemetry
from src.schema import DIGITAL_COLUMNS, REQUIRED_COLUMNS


def test_generator_outputs_expected_data_and_issues():
    df, issues = generate_synthetic_metropt_telemetry(periods=500)
    assert not df.empty and not issues.empty
    assert "Unnamed: 0" in df.columns
    assert set(REQUIRED_COLUMNS).issubset(df.columns)
    assert df[DIGITAL_COLUMNS].stack().isin([0, 1]).mean() > .9


def test_generator_can_omit_raw_index():
    df, _ = generate_synthetic_metropt_telemetry(periods=300, include_raw_index=False)
    assert "Unnamed: 0" not in df.columns
