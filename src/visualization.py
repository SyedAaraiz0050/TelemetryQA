"""Plotly visualization helpers with protective downsampling."""

from __future__ import annotations
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .schema import TIMESTAMP_COL

SEVERITY_COLORS = {"Low": "#2ca02c", "Medium": "#ff7f0e", "High": "#d62728"}


def downsample_for_chart(df: pd.DataFrame, maximum: int = 5000, important_timestamps: pd.Series | list | None = None) -> tuple[pd.DataFrame, bool]:
    """Downsample a trend while retaining rows relevant to findings or anomalies."""
    if len(df) <= maximum: return df, False
    base = df.iloc[::max(1, len(df)//maximum)].copy()
    if important_timestamps is not None and TIMESTAMP_COL in df:
        important = pd.to_datetime(pd.Series(important_timestamps), errors="coerce").dropna().unique()
        retained = df[df[TIMESTAMP_COL].isin(important)]
        base = pd.concat([base, retained], ignore_index=False).drop_duplicates().sort_values(TIMESTAMP_COL)
    return base, True


def signal_chart(df: pd.DataFrame, signals: list[str], title: str, step: bool = False, important_timestamps: pd.Series | list | None = None):
    chart_df, _ = downsample_for_chart(df, important_timestamps=important_timestamps); fig = go.Figure()
    for signal in signals:
        if signal in chart_df: fig.add_trace(go.Scatter(x=chart_df[TIMESTAMP_COL], y=chart_df[signal], name=signal, mode="lines", line_shape="hv" if step else "linear"))
    return fig.update_layout(title=title, xaxis_title="Timestamp", yaxis_title="Value", legend_title="Signal", height=420)


def count_chart(df: pd.DataFrame, column: str, title: str):
    counts = df[column].value_counts().rename_axis(column).reset_index(name="Count") if not df.empty else pd.DataFrame({column: [], "Count": []})
    return px.bar(counts, x=column, y="Count", title=title)


def anomaly_timeline(df: pd.DataFrame, anomalies: pd.DataFrame, signal: str):
    fig = signal_chart(df, [signal], f"Anomaly timeline: {signal}")
    candidates = anomalies[anomalies["signal"] == signal] if not anomalies.empty else anomalies
    if not candidates.empty:
        values = (df.groupby(TIMESTAMP_COL, dropna=True)[signal].mean() if signal in df else pd.Series(dtype=float))
        fig.add_trace(go.Scatter(x=candidates["timestamp"], y=candidates["timestamp"].map(values), mode="markers", name="Anomaly candidate", marker={"size": 9, "color": candidates["severity"].map(SEVERITY_COLORS)}))
    return fig
