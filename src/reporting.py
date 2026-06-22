"""Markdown report creation for engineering QA handoffs."""

from __future__ import annotations
import pandas as pd

from .data_loader import infer_sampling_interval, sampling_interval_statistics
from .schema import ANALOG_COLUMNS, TIMESTAMP_COL


def _table(series: pd.Series, first: str) -> str:
    if series.empty: return "No findings."
    return "\n".join([f"| {first} | Count |", "|---|---:|"] + [f"| {key} | {value} |" for key, value in series.items()])


def generate_markdown_report(df: pd.DataFrame, issues_df: pd.DataFrame, anomalies_df: pd.DataFrame, score_summary: dict, anomaly_summary_df: pd.DataFrame | None = None, qa_parameters: dict | None = None) -> str:
    """Create a concise Markdown engineering QA report."""
    timestamps = pd.to_datetime(df.get(TIMESTAMP_COL), errors="coerce")
    interval = infer_sampling_interval(df)
    interval_stats = sampling_interval_statistics(df)
    severity = issues_df["severity"].value_counts() if not issues_df.empty else pd.Series(dtype=int)
    issue_types = issues_df["issue_type"].value_counts() if not issues_df.empty else pd.Series(dtype=int)
    observations = []
    for signal in ANALOG_COLUMNS:
        if signal in df:
            observations.append(f"- **{signal}**: {int(df[signal].isna().sum())} missing readings; {int((anomalies_df.get('signal', pd.Series(dtype=str)) == signal).sum())} anomaly candidates.")
    actions = [] if issues_df.empty else list(dict.fromkeys(issues_df["recommended_action"].dropna().tolist()))
    anomaly_summary_df = anomaly_summary_df if anomaly_summary_df is not None else pd.DataFrame()
    candidate_cap_lines = []
    if not anomaly_summary_df.empty:
        for _, item in anomaly_summary_df.iterrows():
            cap_note = "; cap applied" if item.get("cap_applied", False) else ""
            candidate_cap_lines.append(f"- {item['method']} — {item['signal']}: {item['total_candidates']:,} total candidates, {item['returned_candidates']:,} returned ({item['evaluation_scope']}){cap_note}.")
    parameters = qa_parameters or {}
    parameter_lines = [f"- {key}: {value}" for key, value in parameters.items()]
    affected_rate = score_summary.get("affected_row_instance_rate")
    affected_rate_text = f"{affected_rate:.2%}" if affected_rate is not None else "Not calculated"
    return f"""# TelemetryQA Engineering Report

## Dataset Summary

- Records analyzed: {len(df):,}
- Time range: {timestamps.min()} to {timestamps.max()}
- Inferred sampling interval: {interval or 'Unavailable'}
- Most common interval: {interval_stats['mode'] or 'Unavailable'}
- 95th percentile interval: {interval_stats['p95'] or 'Unavailable'}
- Maximum interval: {interval_stats['maximum'] or 'Unavailable'}
- Communication-gap threshold: {interval_stats['gap_threshold'] or 'Unavailable'}
- Analog signals reviewed: {sum(c in df for c in ANALOG_COLUMNS)}

## Readiness Score

**{score_summary['score']}/100 — {score_summary['status']}**  
{score_summary['summary']}

Readiness is calculated from deterministic data-quality findings only. Statistical anomaly candidates do not directly change the score.

- Reported affected-row instances: {score_summary.get('affected_row_instances', 0):,} ({affected_rate_text}; instances can overlap across checks)
- Informational findings excluded from readiness: {score_summary.get('informational_issue_count', 0):,}
- Total readiness penalty after issue-type caps: {score_summary.get('penalty_total', 0)}

## Key Findings

- Total quality findings: {len(issues_df):,}
- High-severity findings: {score_summary['high_count']:,}
- Anomaly candidates: {len(anomalies_df):,}

## Issues by Severity

{_table(severity, 'Severity')}

## Issues by Type

{_table(issue_types, 'Issue type')}

## Signal-Level Observations

{chr(10).join(observations) or 'No analog signals were available for observation.'}

## Anomaly Detection Summary

Anomaly methods produced {len(anomalies_df):,} candidates for engineering review. They support data-quality triage and are not equipment fault diagnoses.

{chr(10).join(candidate_cap_lines) or 'No anomaly candidate summary available.'}

## QA Parameters

{chr(10).join(parameter_lines) or '- Default QA parameters were used.'}

## Recommended Engineering Actions

{chr(10).join(f'- {action}' for action in actions) or '- No corrective actions generated.'}

## Limitations

This QA workflow evaluates exported telemetry quality. It does not diagnose equipment faults, predict failure, or substitute for engineering investigation and source-system context.

## Next Steps

Address high-severity findings, validate corrections against raw logs, then rerun TelemetryQA before dashboarding, reporting, digital-twin integration, or ML analysis.
"""
