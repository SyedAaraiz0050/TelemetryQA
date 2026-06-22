"""Deterministic, explainable data-quality checks for telemetry."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_loader import infer_sampling_interval
from .schema import ANALOG_COLUMNS, ANALOG_RANGES, DIGITAL_COLUMNS, TIMESTAMP_COL

ISSUE_COLUMNS = ["check_name", "issue_type", "severity", "signal", "timestamp", "end_timestamp", "affected_rows", "description", "recommended_action"]
ACTIONS = {
    "MISSING_TIMESTAMP": "Review source logging system and confirm timestamp export configuration.",
    "DUPLICATE_TIMESTAMP": "Check data export process for repeated records or merge errors.",
    "COMMUNICATION_GAP": "Review logging continuity and confirm whether data was downsampled or interrupted.",
    "TIMESTAMP_DISCONTINUITY": "Confirm whether this historical timestamp discontinuity is expected before using the data for continuous analysis.",
    "MISSING_ANALOG_READING": "Inspect sensor logging pipeline and confirm whether nulls represent missing samples or true inactive periods.",
    "OUT_OF_RANGE": "Review sensor calibration, unit conversion, and data ingestion assumptions.",
    "FLATLINE": "Verify sensor operation, calibration, or possible stuck readings.",
    "SPIKE": "Review raw logs around the spike and confirm whether the value is physical, electrical noise, or ingestion error.",
    "HIGH_NOISE": "Review signal noise, shielding, and ingestion behavior in the affected time window.",
    "INVALID_DIGITAL_STATE": "Confirm digital signal encoding and convert states to a consistent 0/1 representation.",
    "SIGNAL_INCONSISTENCY": "Review related signals together before using the dataset for ML or customer-facing reporting.",
    "CONSTANT_COLUMN": "Verify whether this signal is expected to be fixed or is a stuck data channel.",
    "TIMESTAMP_MONOTONICITY": "Sort data by timestamp and investigate backward time jumps before analysis.",
    "DUPLICATE_ROW": "Check the source export or merge process for repeated complete records.",
    "TYPE_COERCION_FAILURE": "Review source export formatting and confirm numeric signal encoding.",
}


def _issue(check: str, issue_type: str, severity: str, signal: str, timestamp, end_timestamp, affected_rows: int, description: str) -> dict:
    return {"check_name": check, "issue_type": issue_type, "severity": severity, "signal": signal, "timestamp": timestamp, "end_timestamp": end_timestamp, "affected_rows": int(affected_rows), "description": description, "recommended_action": ACTIONS.get(issue_type, "Review the affected telemetry before downstream use.")}


def _runs(mask: pd.Series, minimum: int = 1) -> list[tuple[int, int]]:
    values = mask.fillna(False).to_numpy(dtype=bool)
    starts = np.flatnonzero(values & np.r_[True, ~values[:-1]])
    ends = np.flatnonzero(values & np.r_[~values[1:], True])
    return [(int(s), int(e)) for s, e in zip(starts, ends) if e - s + 1 >= minimum]


def _control_transition_mask(df: pd.DataFrame, radius: int = 2) -> pd.Series:
    """Mark samples around controller state changes that can cause expected jumps."""
    transitions = pd.Series(False, index=df.index)
    for column in {"COMP", "MPG", "DV_eletric"}.intersection(df.columns):
        transitions |= df[column].diff().ne(0)
    return transitions.rolling(radius * 2 + 1, center=True, min_periods=1).max().astype(bool)


def run_quality_checks(df: pd.DataFrame, continuity_required: bool = False, include_domain_consistency_checks: bool = False, include_signal_behavior_checks: bool = False) -> pd.DataFrame:
    """Run deterministic checks without assuming undocumented control-signal semantics.

    Historical exports can contain intentional timestamp discontinuities, so gaps
    are informational unless continuous telemetry is explicitly required. Relationship and signal-behavior checks are optional because control encodings,
    normal operating modes, and expected dynamics vary across exports. Core schema,
    continuity, completeness, range, duplicate, and digital-state checks always run.
    """
    records: list[dict] = []
    timestamps = pd.to_datetime(df.get(TIMESTAMP_COL), errors="coerce")
    n = max(len(df), 1)
    missing_ts = timestamps.isna()
    if missing_ts.any(): records.append(_issue("missing_timestamps", "MISSING_TIMESTAMP", "High", TIMESTAMP_COL, pd.NaT, pd.NaT, missing_ts.sum(), "Rows contain missing or invalid timestamps."))
    coercion_failures = df.attrs.get("numeric_coercion_failures", {})
    for signal, details in coercion_failures.items():
        indices = [index for index in details.get("indices", []) if index in df.index]
        if not indices:
            continue
        failure_times = timestamps.loc[indices]
        examples = ", ".join(details.get("examples", []))
        records.append(_issue("numeric_type_coercion", "TYPE_COERCION_FAILURE", "Medium", signal, failure_times.min(), failure_times.max(), len(indices), f"Non-numeric source values became null during numeric conversion. Examples: {examples}."))
    valid = timestamps.dropna()
    duplicates = valid.duplicated(keep=False)
    if duplicates.any():
        count = int(duplicates.sum()); records.append(_issue("duplicate_timestamps", "DUPLICATE_TIMESTAMP", "High" if count/n > .02 else "Medium", TIMESTAMP_COL, valid[duplicates].iloc[0], valid[duplicates].iloc[-1], count, "Repeated timestamps found."))
    duplicate_rows = df.duplicated(keep=False)
    if duplicate_rows.any():
        records.append(_issue("duplicate_rows", "DUPLICATE_ROW", "High" if duplicate_rows.mean() > .02 else "Medium", "all_columns", timestamps[duplicate_rows].min(), timestamps[duplicate_rows].max(), duplicate_rows.sum(), "Complete duplicate records found across all columns."))
    interval = infer_sampling_interval(df)
    control_transitions = _control_transition_mask(df)
    window = max(30, int(pd.Timedelta("10min") / interval)) if interval > pd.Timedelta(0) else 30
    ordered = timestamps.dropna().sort_values()
    if interval > pd.Timedelta(0) and len(ordered) > 1:
        gaps = ordered.diff() > interval * 2
        for end in ordered[gaps]:
            start = ordered[ordered < end].iloc[-1]; duration = end - start
            if continuity_required:
                severity = "High" if duration > interval * 10 or gaps.sum() > 2 else "Medium"
                issue_type = "COMMUNICATION_GAP"
                description = f"Timestamp gap of {duration} exceeds twice the inferred interval while continuous telemetry is required."
            else:
                severity = "Low"
                issue_type = "TIMESTAMP_DISCONTINUITY"
                description = f"Historical timestamp discontinuity of {duration}; shown for traceability but excluded from readiness scoring."
            records.append(_issue("communication_gaps", issue_type, severity, TIMESTAMP_COL, start, end, 1, description))
    for signal in ANALOG_COLUMNS:
        if signal not in df: continue
        missing = df[signal].isna(); count = int(missing.sum())
        if count:
            ratio = count/n; sev = "Low" if ratio < .01 else "Medium" if ratio <= .05 else "High"
            records.append(_issue("missing_analog_readings", "MISSING_ANALOG_READING", sev, signal, timestamps[missing].min(), timestamps[missing].max(), count, f"{count} missing readings in {signal}."))
        low, high = ANALOG_RANGES[signal]; values = df[signal]; invalid = (values < low) | (values > high)
        if invalid.any():
            extreme = (values < low - max(1, abs(low)*.25)) | (values > high + max(1, abs(high)*.25))
            records.append(_issue("analog_range", "OUT_OF_RANGE", "High" if extreme.any() else "Medium", signal, timestamps[invalid].min(), timestamps[invalid].max(), invalid.sum(), f"Values fall outside configured range [{low}, {high}]."))
        if values.dropna().nunique() <= 1 and values.notna().any(): records.append(_issue("constant_column", "CONSTANT_COLUMN", "Medium", signal, timestamps.min(), timestamps.max(), values.notna().sum(), "Entire signal is constant or nearly constant."))
        if include_signal_behavior_checks:
            # Controlled off states can have very little variation. Treat a signal as
            # flatlined only when it is effectively constant, not merely quiet.
            std = values.rolling(window, min_periods=window).std(); flat = std < 1e-5
            for start, end in _runs(flat, window):
                records.append(_issue("sensor_flatline", "FLATLINE", "High" if end-start+1 >= window*3 else "Medium", signal, timestamps.iloc[start], timestamps.iloc[end], end-start+1, "Signal variation remains below the flatline threshold."))
            # A data-quality spike must be an abrupt local change, not merely a
            # value in a legitimate high/low operating mode. Work from first
            # differences and ignore the immediate vicinity of controller changes.
            deltas = values.diff().abs()
            delta_median = deltas.median(); delta_mad = (deltas - delta_median).abs().median()
            delta_scale = delta_mad if pd.notna(delta_mad) and delta_mad > 0 else deltas.std()
            if pd.notna(delta_scale) and delta_scale > 0:
                delta_score = .6745 * (deltas - delta_median).abs() / delta_scale
                spikes = (delta_score > 6) & ~control_transitions
                for start, end in _runs(spikes, 1):
                    severity = "High" if delta_score.iloc[start:end + 1].max() > 10 else "Medium"
                    records.append(_issue("sudden_spikes", "SPIKE", severity, signal, timestamps.iloc[start], timestamps.iloc[end], end-start+1, "Abrupt local change exceeds the robust first-difference baseline."))
                # Noise needs repeated abrupt movements inside a local window. A
                # lone operating transition cannot satisfy this density requirement.
                frequent_jumps = spikes.rolling(window, min_periods=1).sum() >= max(5, window // 10)
                for start, end in _runs(frequent_jumps, max(3, window // 4)):
                    records.append(_issue("high_noise", "HIGH_NOISE", "Medium", signal, timestamps.iloc[start], timestamps.iloc[end], end-start+1, "A local window contains repeated abrupt changes beyond the robust baseline."))
    for signal in DIGITAL_COLUMNS:
        if signal not in df: continue
        invalid = ~df[signal].isin([0, 1]) | df[signal].isna()
        if invalid.any(): records.append(_issue("digital_states", "INVALID_DIGITAL_STATE", "High" if invalid.mean() > .05 else "Medium", signal, timestamps[invalid].min(), timestamps[invalid].max(), invalid.sum(), "Digital values are missing or outside 0/1."))
    sustained_window = max(5, window)
    if include_domain_consistency_checks and {"MPG", "Motor_current"}.issubset(df):
        # MPG alone can legitimately remain high during an inactive state in
        # real controller logs. If a compressor state is available, require it
        # to be active before calling the relationship inconsistent.
        mask = (df["MPG"] == 1) & (df["Motor_current"] < 1)
        if "COMP" in df:
            mask &= df["COMP"] == 1
        for start, end in _runs(mask, sustained_window): records.append(_issue("signal_consistency", "SIGNAL_INCONSISTENCY", "High" if end-start > sustained_window * 3 else "Medium", "Motor_current/MPG", timestamps.iloc[start], timestamps.iloc[end], end-start+1, "Load state is active while motor current remains near zero."))
    if include_domain_consistency_checks and {"Reservoirs", "TP3"}.issubset(df):
        mask = (df["Reservoirs"] - df["TP3"]).abs() > 2
        for start, end in _runs(mask, sustained_window): records.append(_issue("signal_consistency", "SIGNAL_INCONSISTENCY", "Medium", "Reservoirs/TP3", timestamps.iloc[start], timestamps.iloc[end], end-start+1, "Reservoirs and TP3 differ by more than 2.0 for a sustained window."))
    if include_domain_consistency_checks and "Oil_level" in df:
        for start, end in _runs(df["Oil_level"] == 1, sustained_window): records.append(_issue("signal_consistency", "SIGNAL_INCONSISTENCY", "Medium", "Oil_level", timestamps.iloc[start], timestamps.iloc[end], end-start+1, "Oil level active for a sustained window."))
    backwards = timestamps.diff() < pd.Timedelta(0)
    if backwards.any(): records.append(_issue("timestamp_monotonicity", "TIMESTAMP_MONOTONICITY", "High" if backwards.sum() > 2 else "Medium", TIMESTAMP_COL, timestamps[backwards].min(), timestamps[backwards].max(), backwards.sum(), "Timestamps move backward in input order."))
    return pd.DataFrame(records, columns=ISSUE_COLUMNS)
