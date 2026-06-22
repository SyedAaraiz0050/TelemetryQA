"""Explainable anomaly-candidate detection for analog telemetry signals."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_loader import infer_sampling_interval
from .schema import ANALOG_COLUMNS, TIMESTAMP_COL

ANOMALY_COLUMNS = ["timestamp", "signal", "method", "anomaly_score", "severity", "description"]
ANOMALY_SUMMARY_COLUMNS = ["method", "signal", "total_candidates", "returned_candidates", "cap_applied", "evaluated_rows", "evaluation_scope"]


def _severity(score: float) -> str:
    return "High" if abs(score) > 6 else "Medium"


def _frame(records: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(records, columns=ANOMALY_COLUMNS)


def _attach_summary(frame: pd.DataFrame, summary: list[dict]) -> pd.DataFrame:
    """Attach cap metadata without changing the public anomaly dataframe schema."""
    frame.attrs["candidate_summary"] = summary
    return frame


def robust_z_score_anomalies(df: pd.DataFrame, signals: list[str] | None = None, max_candidates_per_signal: int = 1_000) -> pd.DataFrame:
    """Return modified-z-score anomaly candidates for the chosen analog signals."""
    records = []; summaries = []; signals = signals or [x for x in ANALOG_COLUMNS if x in df]
    timestamps = pd.to_datetime(df[TIMESTAMP_COL], errors="coerce")
    for signal in signals:
        values = pd.to_numeric(df[signal], errors="coerce"); median = values.median(); mad = (values - median).abs().median()
        denominator = mad if mad > 0 else values.std()
        if not pd.notna(denominator) or denominator == 0:
            summaries.append({"method": "Robust modified z-score", "signal": signal, "total_candidates": 0, "returned_candidates": 0, "cap_applied": False, "evaluated_rows": len(values), "evaluation_scope": "full selected range"})
            continue
        scores = .6745 * (values - median) / denominator
        all_candidates = scores[scores.abs() > 3.5]
        candidate_indices = all_candidates.abs().nlargest(max_candidates_per_signal).index
        summaries.append({"method": "Robust modified z-score", "signal": signal, "total_candidates": int(len(all_candidates)), "returned_candidates": int(len(candidate_indices)), "cap_applied": len(all_candidates) > len(candidate_indices), "evaluated_rows": len(values), "evaluation_scope": "full selected range"})
        for index in candidate_indices:
            score = float(scores.loc[index])
            records.append({"timestamp": timestamps.loc[index], "signal": signal, "method": "Robust modified z-score", "anomaly_score": score, "severity": _severity(score), "description": "Candidate differs substantially from the signal-wide robust baseline."})
    return _attach_summary(_frame(records), summaries)


def rolling_median_anomalies(df: pd.DataFrame, signals: list[str] | None = None, max_candidates_per_signal: int = 1_000) -> pd.DataFrame:
    """Return local-median anomaly candidates, safely handling zero local MAD."""
    records = []; summaries = []; signals = signals or [x for x in ANALOG_COLUMNS if x in df]
    interval = infer_sampling_interval(df); window = max(30, int(pd.Timedelta("10min") / interval)) if interval > pd.Timedelta(0) else 30
    timestamps = pd.to_datetime(df[TIMESTAMP_COL], errors="coerce")
    for signal in signals:
        values = pd.to_numeric(df[signal], errors="coerce")
        minimum_periods = max(5, window // 3)
        if values.notna().sum() < minimum_periods:
            summaries.append({"method": "Rolling median deviation", "signal": signal, "total_candidates": 0, "returned_candidates": 0, "cap_applied": False, "evaluated_rows": len(values), "evaluation_scope": "full selected range"})
            continue
        median = values.rolling(window, center=True, min_periods=minimum_periods).median()
        mad = (values-median).abs().rolling(window, center=True, min_periods=minimum_periods).median()
        std = values.rolling(window, center=True, min_periods=minimum_periods).std()
        scale = mad.where(mad > 0, std)
        scores = .6745 * (values-median).abs() / scale
        all_candidates = scores[scores > 3.5]
        candidate_indices = all_candidates.nlargest(max_candidates_per_signal).index
        summaries.append({"method": "Rolling median deviation", "signal": signal, "total_candidates": int(len(all_candidates)), "returned_candidates": int(len(candidate_indices)), "cap_applied": len(all_candidates) > len(candidate_indices), "evaluated_rows": len(values), "evaluation_scope": "full selected range"})
        for index in candidate_indices:
            score = float(scores.loc[index])
            records.append({"timestamp": timestamps.loc[index], "signal": signal, "method": "Rolling median deviation", "anomaly_score": score, "severity": _severity(score), "description": "Candidate differs from nearby signal behavior."})
    return _attach_summary(_frame(records), summaries)


def isolation_forest_anomalies(df: pd.DataFrame, signals: list[str] | None = None, max_samples: int = 5000, contamination: float = .02, random_state: int = 42) -> pd.DataFrame:
    """Use Isolation Forest as supporting multivariate triage, if scikit-learn is present."""
    try:
        from sklearn.ensemble import IsolationForest
    except ImportError:
        return _attach_summary(_frame([]), [])
    signals = signals or [x for x in ANALOG_COLUMNS if x in df]
    if not signals: return _attach_summary(_frame([]), [])
    working = df[signals].apply(pd.to_numeric, errors="coerce").copy()
    working = working.fillna(working.median()).fillna(0)
    indices = working.index.to_numpy()
    if len(working) > max_samples:
        indices = np.linspace(0, len(working)-1, max_samples, dtype=int); working = working.iloc[indices]
    model = IsolationForest(contamination=contamination, random_state=random_state, n_estimators=100)
    labels = model.fit_predict(working); scores = -model.score_samples(working); timestamps = pd.to_datetime(df[TIMESTAMP_COL], errors="coerce")
    records = []
    for pos, label in enumerate(labels):
        if label == -1:
            row = int(indices[pos]); records.append({"timestamp": timestamps.iloc[row], "signal": "Multivariate analog signals", "method": "Isolation Forest", "anomaly_score": float(scores[pos]), "severity": "Medium", "description": "Supporting multivariate anomaly candidate; review alongside deterministic checks."})
    summary = [{"method": "Isolation Forest", "signal": "Multivariate analog signals", "total_candidates": int((labels == -1).sum()), "returned_candidates": int(len(records)), "cap_applied": False, "evaluated_rows": int(len(working)), "evaluation_scope": "representative sample" if len(df) > len(working) else "full selected range"}]
    return _attach_summary(_frame(records), summary)


def detect_anomalies(df: pd.DataFrame, signals: list[str] | None = None, include_isolation_forest: bool = True, max_candidates_per_signal: int = 1_000, isolation_contamination: float = .02, include_summary: bool = False) -> pd.DataFrame | tuple[pd.DataFrame, pd.DataFrame]:
    """Run supported anomaly methods and apply a transition-aware Motor_current downgrade."""
    frames = [robust_z_score_anomalies(df, signals, max_candidates_per_signal), rolling_median_anomalies(df, signals, max_candidates_per_signal)]
    if include_isolation_forest: frames.append(isolation_forest_anomalies(df, signals, contamination=isolation_contamination))
    summaries = [item for frame in frames for item in frame.attrs.get("candidate_summary", [])]
    summary_df = pd.DataFrame(summaries, columns=ANOMALY_SUMMARY_COLUMNS)
    non_empty_frames = [frame for frame in frames if not frame.empty]
    result = pd.concat(non_empty_frames, ignore_index=True) if non_empty_frames else _frame([])
    if result.empty:
        empty = _frame([])
        return (empty, summary_df) if include_summary else empty
    if {"MPG", "COMP", "DV_eletric"}.intersection(df.columns):
        transition = pd.Series(False, index=df.index)
        for col in {"MPG", "COMP", "DV_eletric"}.intersection(df.columns): transition |= df[col].diff().ne(0)
        expanded = transition.rolling(5, center=True, min_periods=1).max().astype(bool)
        transition_times = set(pd.to_datetime(df.loc[expanded, TIMESTAMP_COL], errors="coerce").dropna())
        mask = (result["signal"] == "Motor_current") & (result["severity"] == "High") & result["timestamp"].isin(transition_times)
        result.loc[mask, "severity"] = "Medium"
        result.loc[mask, "description"] += " Severity adjusted near a control-state transition."
    result = result.sort_values("timestamp", na_position="last").reset_index(drop=True)
    return (result, summary_df) if include_summary else result
