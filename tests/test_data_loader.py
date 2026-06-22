import pandas as pd
from src.data_loader import normalize_columns, standardize_telemetry_df, validate_required_columns


def test_aliases_and_raw_index_are_normalized():
    raw = pd.DataFrame({"Unnamed: 0": [1], "Timestamp": ["2020-01-01"], "DV electric": [1], "Motor Current": [2], "Oil Temperature": [50]})
    result = standardize_telemetry_df(raw)
    assert "timestamp" in result and "raw_index" in result
    assert {"DV_eletric", "Motor_current", "Oil_temperature"}.issubset(result)


def test_missing_required_columns_are_listed():
    assert "TP2" in validate_required_columns(normalize_columns(pd.DataFrame({"timestamp": []})))
