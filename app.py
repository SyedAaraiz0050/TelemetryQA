"""Streamlit orchestration layer for TelemetryQA."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import streamlit as st

from src.anomaly_detection import detect_anomalies
from src.data_generator import generate_synthetic_metropt_telemetry
from src.data_loader import infer_sampling_interval, load_telemetry_csv
from src.quality_checks import run_quality_checks
from src.reporting import generate_markdown_report
from src.scoring import calculate_readiness_score
from src.schema import ANALOG_COLUMNS, DIGITAL_COLUMNS, TIMESTAMP_COL
from src.utils import to_csv_bytes
from src.visualization import anomaly_timeline, count_chart, downsample_for_chart, signal_chart

st.set_page_config(page_title="TelemetryQA", page_icon="✓", layout="wide")
st.title("TelemetryQA")
st.caption("Data Quality Gate for Industrial Time-Series Telemetry")

CANDIDATE_BENCHMARK_PATHS = [
    Path("data") / "MetroPT3_AirCompressor.csv",
    Path("data") / "MetroPT3(AirCompressor).csv",
    Path("MetroPT3(AirCompressor).csv") / "MetroPT3(AirCompressor).csv",
    Path("MetroPT3(AirCompressor).csv"),
]
BENCHMARK_PATH = next((path for path in CANDIDATE_BENCHMARK_PATHS if path.is_file()), None)


def load_csv_from_file(file) -> pd.DataFrame:
    """Load once into session state without copying a large upload into a cache."""
    if hasattr(file, "seek"):
        file.seek(0)
    return load_telemetry_csv(file)


def set_telemetry(df: pd.DataFrame, source: str) -> None:
    """Replace the active dataset and invalidate results from a different source."""
    st.session_state["telemetry"] = df
    st.session_state["telemetry_source"] = source
    st.session_state.pop("results", None)

with st.sidebar:
    st.header("Data source")
    sample_size = st.selectbox("Synthetic dataset size", {"1 hour (360 samples)": 360, "1 day (8,640 samples)": 8640, "7 days (60,480 samples)": 60480}.items(), format_func=lambda x: x[0])[1]
    generate = st.button("Generate synthetic MetroPT-style dataset", use_container_width=True)
    load_benchmark = st.button("Load local MetroPT benchmark", disabled=BENCHMARK_PATH is None, use_container_width=True)
    if BENCHMARK_PATH is None:
        st.caption("Optional benchmark CSV not found. Upload a file or use synthetic data.")
    upload = st.file_uploader("Upload MetroPT-style CSV", type="csv")

if generate:
    telemetry, ground_truth = generate_synthetic_metropt_telemetry(periods=sample_size)
    set_telemetry(load_csv_from_file(io.StringIO(telemetry.to_csv(index=False))), "Synthetic MetroPT-style dataset")
    st.session_state["ground_truth"] = ground_truth
if load_benchmark and BENCHMARK_PATH is not None:
    set_telemetry(load_csv_from_file(str(BENCHMARK_PATH)), "Supplied MetroPT benchmark")
if upload is not None and st.session_state.get("upload_signature") != (upload.name, upload.size):
    try:
        set_telemetry(load_csv_from_file(upload), f"Uploaded file: {upload.name}")
        st.session_state["upload_signature"] = (upload.name, upload.size)
    except ValueError as exc:
        st.error(str(exc))

if "telemetry" not in st.session_state:
    st.info("Generate a MetroPT-style sample dataset or upload a CSV to begin.")
    st.stop()

df = st.session_state["telemetry"]
st.caption(st.session_state.get("telemetry_source", "Telemetry dataset"))
with st.sidebar:
    analog_selection = st.multiselect("Analog signals", [x for x in ANALOG_COLUMNS if x in df], default=[x for x in ["TP3", "Motor_current"] if x in df])
    digital_selection = st.multiselect("Digital signals", [x for x in DIGITAL_COLUMNS if x in df], default=[x for x in ["COMP", "MPG"] if x in df])
    dates = pd.to_datetime(df[TIMESTAMP_COL], errors="coerce").dropna()
    if not dates.empty:
        selected_dates = st.slider("Time range", min_value=dates.min().to_pydatetime(), max_value=dates.max().to_pydatetime(), value=(dates.min().to_pydatetime(), dates.max().to_pydatetime()))
        view_df = df[(df[TIMESTAMP_COL] >= selected_dates[0]) & (df[TIMESTAMP_COL] <= selected_dates[1])]
    else:
        view_df = df
    analysis_scope = st.selectbox("Analysis scope", ["Full selected range", "Fast demo: first 50,000 rows"], help="Fast demo mode limits QA processing after the selected time filter. It does not alter the uploaded source file.")
    continuity_mode = st.selectbox("Telemetry continuity requirement", ["Historical reporting / intermittent telemetry", "Continuous telemetry required (ML / digital twin)"], help="Historical exports can contain expected timestamp discontinuities. Select continuous only when uninterrupted cadence is a hard downstream requirement.")
    include_signal_behavior_checks = st.checkbox("Enable signal-behavior checks", value=False, help="Runs flatline, local spike, and high-noise heuristics. Leave off unless normal operating behavior is understood.")
    include_domain_consistency_checks = st.checkbox("Enable domain relationship checks", value=False, help="Uses assumed relationships between control and sensor fields. Leave off unless the source-system signal semantics are confirmed.")
    isolation_contamination = st.selectbox("Isolation Forest contamination", [0.005, 0.01, 0.02, 0.05], index=2, format_func=lambda value: f"{value:.1%}")
    run = st.button("Run Telemetry QA", type="primary", use_container_width=True)

analysis_df = view_df if analysis_scope == "Full selected range" else view_df.head(50_000).copy()
continuity_required = continuity_mode.startswith("Continuous")

if run:
    with st.spinner("Running deterministic data-quality checks..."):
        issues = run_quality_checks(analysis_df, continuity_required=continuity_required, include_domain_consistency_checks=include_domain_consistency_checks, include_signal_behavior_checks=include_signal_behavior_checks)
    with st.spinner("Running statistical anomaly triage..."):
        anomalies, anomaly_summary = detect_anomalies(analysis_df, analog_selection or None, isolation_contamination=isolation_contamination, include_summary=True)
    qa_parameters = {"Analysis scope": analysis_scope, "Telemetry continuity requirement": continuity_mode, "Signal-behavior checks": "Enabled" if include_signal_behavior_checks else "Disabled (default)", "Domain relationship checks": "Enabled" if include_domain_consistency_checks else "Disabled (default)", "Isolation Forest contamination": f"{isolation_contamination:.1%}", "Explainable anomaly cap": "1,000 strongest candidates per signal/method", "Readiness score inputs": "Deterministic quality findings only"}
    score = calculate_readiness_score(issues, total_records=len(analysis_df))
    report = generate_markdown_report(analysis_df, issues, anomalies, score, anomaly_summary, qa_parameters)
    result_signature = (len(analysis_df), analysis_df[TIMESTAMP_COL].min(), analysis_df[TIMESTAMP_COL].max(), tuple(analog_selection), tuple(digital_selection), analysis_scope, continuity_mode, include_signal_behavior_checks, include_domain_consistency_checks, isolation_contamination)
    st.session_state["results"] = (issues, anomalies, anomaly_summary, score, report, result_signature)

st.subheader("Dataset preview")
st.dataframe(view_df.head(25), use_container_width=True)
if len(analysis_df) < len(view_df):
    st.caption(f"Fast demo mode will analyze the first {len(analysis_df):,} rows of the selected {len(view_df):,}-row range.")

if "results" not in st.session_state:
    st.info("Choose signals and select **Run Telemetry QA** to generate the dashboard.")
    st.stop()

issues, anomalies, anomaly_summary, score, report, result_signature = st.session_state["results"]
current_signature = (len(analysis_df), analysis_df[TIMESTAMP_COL].min(), analysis_df[TIMESTAMP_COL].max(), tuple(analog_selection), tuple(digital_selection), analysis_scope, continuity_mode, include_signal_behavior_checks, include_domain_consistency_checks, isolation_contamination)
if result_signature != current_signature:
    st.warning("The selected time range or analog signals changed. Run Telemetry QA again to refresh the findings.")
tabs = st.tabs(["Overview", "Data Quality", "Signal Health", "Anomaly Detection", "Engineering Report", "About Project"])

with tabs[0]:
    st.subheader("Telemetry Readiness Score")
    columns = st.columns(5)
    columns[0].metric("Readiness", f"{score['score']}/100", score["status"])
    columns[1].metric("Records analyzed", f"{len(analysis_df):,}")
    columns[2].metric("Sampling interval", str(infer_sampling_interval(analysis_df)))
    columns[3].metric("Total issues", f"{len(issues):,}")
    columns[4].metric("High-severity issues", score["high_count"])
    if analog_selection:
        important_times = pd.concat([issues["timestamp"], anomalies["timestamp"]], ignore_index=True) if not issues.empty else anomalies["timestamp"]
        shown, sampled = downsample_for_chart(analysis_df, important_timestamps=important_times)
        if sampled: st.caption("Charts are downsampled for performance; checks use the full selected dataset.")
        st.plotly_chart(signal_chart(shown, analog_selection, "Analog signals over time", important_timestamps=important_times), use_container_width=True)
    if digital_selection: st.plotly_chart(signal_chart(analysis_df, digital_selection, "Digital signals over time", step=True), use_container_width=True)

with tabs[1]:
    st.subheader("Data Quality Findings")
    left, right = st.columns(2)
    with left: st.plotly_chart(count_chart(issues, "issue_type", "Issues by type"), use_container_width=True)
    with right: st.plotly_chart(count_chart(issues, "severity", "Issues by severity"), use_container_width=True)
    st.dataframe(issues, use_container_width=True)

with tabs[2]:
    st.subheader("Signal Health")
    health = []
    for signal in ANALOG_COLUMNS + DIGITAL_COLUMNS:
        if signal in analysis_df:
            signal_issues = issues[issues["signal"].astype(str).str.contains(signal, regex=False)] if not issues.empty else issues
            health.append({"signal": signal, "total records": len(analysis_df), "missing values": int(analysis_df[signal].isna().sum()), "out-of-range count": int((signal_issues["issue_type"] == "OUT_OF_RANGE").sum()), "anomaly count": int((anomalies["signal"] == signal).sum()), "high-severity issue count": int((signal_issues["severity"] == "High").sum())})
    st.dataframe(pd.DataFrame(health), use_container_width=True)
    relationship = [x for x in ["Motor_current", "TP3", "Reservoirs"] if x in analysis_df]
    if relationship: st.plotly_chart(signal_chart(analysis_df, relationship, "Motor current and pressure relationship"), use_container_width=True)

with tabs[3]:
    st.info("Anomaly detection results are intended for engineering triage and data-quality review, not automatic equipment fault diagnosis.")
    if len(view_df) > 100_000:
        st.caption("For this large dataset, each explainable anomaly method retains the 1,000 strongest candidates per selected signal. Isolation Forest uses a representative sample.")
    st.metric("Total anomaly candidates", len(anomalies))
    if analog_selection: st.plotly_chart(anomaly_timeline(analysis_df, anomalies, analog_selection[0]), use_container_width=True)
    st.dataframe(anomalies, use_container_width=True)
    st.subheader("Candidate coverage")
    st.dataframe(anomaly_summary, use_container_width=True)

with tabs[4]:
    st.subheader("Engineering Summary")
    st.markdown(report)
    st.download_button("Export cleaned data", to_csv_bytes(analysis_df), "cleaned_telemetry.csv", "text/csv")
    st.download_button("Export issue report", to_csv_bytes(issues), "issue_report.csv", "text/csv")
    st.download_button("Export anomaly report", to_csv_bytes(anomalies), "anomaly_report.csv", "text/csv")
    st.download_button("Export engineering report", report.encode("utf-8"), "telemetry_qa_report.md", "text/markdown")

with tabs[5]:
    st.subheader("About Project")
    st.write("This project uses a MetroPT-3-style industrial telemetry format as a public benchmark for data-quality and anomaly-triage workflows. It is not compressor-specific and does not claim to diagnose equipment failures. The goal is to demonstrate how field or equipment telemetry can be validated before dashboarding, reporting, digital twin integration, or ML analysis.")
