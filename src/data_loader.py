"""CSV ingestion, standardization, and timestamp utilities."""

from __future__ import annotations

from typing import BinaryIO
import pandas as pd

from .schema import ANALOG_COLUMNS, DIGITAL_COLUMNS, RAW_INDEX_COLS, REQUIRED_COLUMNS, TIMESTAMP_COL, canonical_column_name


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize aliases and preserve a raw sample index when a timestamp exists."""
    output = df.copy()
    output.columns = [canonical_column_name(column) for column in output.columns]
    if TIMESTAMP_COL in output.columns:
        for raw_column in RAW_INDEX_COLS:
            if raw_column in output.columns and raw_column != TIMESTAMP_COL:
                output = output.rename(columns={raw_column: "raw_index"})
                break
    else:
        for raw_column in RAW_INDEX_COLS:
            if raw_column in output.columns:
                candidate = pd.to_datetime(output[raw_column], errors="coerce")
                if candidate.notna().any() and candidate.notna().mean() > 0.8:
                    output = output.rename(columns={raw_column: TIMESTAMP_COL})
                break
    return output


def validate_required_columns(df: pd.DataFrame) -> list[str]:
    """Return required canonical columns absent from *df*."""
    return [column for column in REQUIRED_COLUMNS if column not in df.columns]


def standardize_telemetry_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize names, parse timestamps, and coerce sensor fields to numeric values."""
    output = normalize_columns(df)
    coercion_failures: dict[str, dict[str, object]] = {}
    if TIMESTAMP_COL in output.columns:
        output[TIMESTAMP_COL] = pd.to_datetime(output[TIMESTAMP_COL], errors="coerce")
    for column in ANALOG_COLUMNS + DIGITAL_COLUMNS:
        if column in output.columns:
            raw_values = output[column].copy()
            numeric_values = pd.to_numeric(raw_values, errors="coerce")
            failed = raw_values.notna() & numeric_values.isna()
            if failed.any():
                coercion_failures[column] = {
                    "count": int(failed.sum()),
                    "indices": output.index[failed].tolist(),
                    "examples": raw_values[failed].astype(str).head(3).tolist(),
                }
            output[column] = numeric_values
    # DataFrame attrs retain provenance without changing the public telemetry schema.
    output.attrs["numeric_coercion_failures"] = coercion_failures
    return output


def load_telemetry_csv(file: str | BinaryIO) -> pd.DataFrame:
    """Load a MetroPT-style CSV and raise a readable error for missing columns."""
    try:
        raw = pd.read_csv(file, low_memory=False)
    except Exception as exc:
        raise ValueError(f"Unable to read CSV: {exc}") from exc
    standardized = standardize_telemetry_df(raw)
    missing = validate_required_columns(standardized)
    if missing:
        raise ValueError("Missing required MetroPT-style columns: " + ", ".join(missing))
    return standardized


def infer_sampling_interval(df: pd.DataFrame) -> pd.Timedelta:
    """Infer cadence from the median positive timestamp difference."""
    if TIMESTAMP_COL not in df.columns:
        return pd.Timedelta(0)
    timestamps = pd.to_datetime(df[TIMESTAMP_COL], errors="coerce").dropna().sort_values()
    differences = timestamps.diff().dropna()
    differences = differences[differences > pd.Timedelta(0)]
    return differences.median() if not differences.empty else pd.Timedelta(0)


def sampling_interval_statistics(df: pd.DataFrame) -> dict[str, pd.Timedelta | None]:
    """Summarize positive timestamp intervals for transparent gap interpretation."""
    if TIMESTAMP_COL not in df.columns:
        return {"median": None, "mode": None, "p95": None, "maximum": None, "gap_threshold": None}
    timestamps = pd.to_datetime(df[TIMESTAMP_COL], errors="coerce").dropna().sort_values()
    differences = timestamps.diff().dropna()
    differences = differences[differences > pd.Timedelta(0)]
    if differences.empty:
        return {"median": None, "mode": None, "p95": None, "maximum": None, "gap_threshold": None}
    median = differences.median()
    return {
        "median": median,
        "mode": differences.mode().iloc[0],
        "p95": differences.quantile(.95),
        "maximum": differences.max(),
        "gap_threshold": median * 2,
    }
