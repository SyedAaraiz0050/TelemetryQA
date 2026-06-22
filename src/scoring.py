"""Telemetry readiness scoring."""

from __future__ import annotations
import pandas as pd

PENALTIES = {"Low": 1, "Medium": 3, "High": 7}
ISSUE_TYPE_CAPS = {
    "MISSING_TIMESTAMP": 20, "COMMUNICATION_GAP": 20, "INVALID_DIGITAL_STATE": 15,
    "OUT_OF_RANGE": 20, "FLATLINE": 15, "SPIKE": 15, "HIGH_NOISE": 15,
    "SIGNAL_INCONSISTENCY": 15, "DUPLICATE_TIMESTAMP": 15, "DUPLICATE_ROW": 15,
    "TYPE_COERCION_FAILURE": 15, "TIMESTAMP_MONOTONICITY": 20,
}
DEFAULT_ISSUE_TYPE_CAP = 12
INFORMATIONAL_ISSUE_TYPES = {"TIMESTAMP_DISCONTINUITY"}


def calculate_readiness_score(issues_df: pd.DataFrame, total_records: int | None = None) -> dict:
    """Calculate a transparent, impact-aware readiness score from deterministic issues.

    Repeated windows of the same issue type cannot dominate the whole score: their
    severity penalty is capped per issue type. When record count is provided, one
    large affected window also receives a small impact penalty. Statistical anomaly
    candidates are deliberately excluded from this calculation.
    """
    severity = issues_df.get("severity", pd.Series(dtype=str))
    counts = {level: int((severity == level).sum()) for level in PENALTIES}
    penalty_breakdown: list[dict] = []
    total_penalty = 0
    if not issues_df.empty:
        scoring_issues = issues_df if "issue_type" in issues_df else issues_df.assign(issue_type="UNSPECIFIED")
        for issue_type, group in scoring_issues.groupby("issue_type", dropna=False):
            informational = str(issue_type) in INFORMATIONAL_ISSUE_TYPES
            raw_penalty = 0 if informational else int(sum(PENALTIES.get(value, 0) for value in group["severity"]))
            capped_penalty = 0 if informational else min(raw_penalty, ISSUE_TYPE_CAPS.get(str(issue_type), DEFAULT_ISSUE_TYPE_CAP))
            affected_series = pd.to_numeric(group["affected_rows"], errors="coerce").fillna(0) if "affected_rows" in group else pd.Series(0, index=group.index)
            max_affected_rows = int(affected_series.max())
            impact_rate = max_affected_rows / total_records if total_records else None
            impact_penalty = 0 if informational else 5 if impact_rate is not None and impact_rate >= .05 else 2 if impact_rate is not None and impact_rate >= .01 else 0
            total_penalty += capped_penalty + impact_penalty
            penalty_breakdown.append({"issue_type": issue_type, "informational": informational, "raw_severity_penalty": raw_penalty, "capped_severity_penalty": capped_penalty, "impact_penalty": impact_penalty, "largest_issue_affected_rows": max_affected_rows, "largest_issue_affected_rate": impact_rate})
    score = max(0, min(100, 100 - total_penalty))
    if score >= 90: status, summary = "Ready", "Dataset is ready for dashboarding and analysis, with normal engineering oversight."
    elif score >= 75: status, summary = "Usable with warnings", "Dataset is usable but requires engineering review before ML or customer-facing reporting."
    elif score >= 50: status, summary = "Needs review", "Dataset needs targeted data-quality remediation before downstream analysis."
    else: status, summary = "Not ready", "Dataset is not ready for downstream reporting or ML until major quality issues are addressed."
    affected_instances = int(pd.to_numeric(issues_df.get("affected_rows", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
    informational_count = int(issues_df["issue_type"].isin(INFORMATIONAL_ISSUE_TYPES).sum()) if "issue_type" in issues_df else 0
    return {"score": score, "status": status, "low_count": counts["Low"], "medium_count": counts["Medium"], "high_count": counts["High"], "summary": summary, "total_records": total_records, "affected_row_instances": affected_instances, "affected_row_instance_rate": affected_instances / total_records if total_records else None, "informational_issue_count": informational_count, "penalty_total": total_penalty, "penalty_breakdown": penalty_breakdown, "anomalies_included": False}
