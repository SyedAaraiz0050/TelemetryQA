"""Print a compact profile of the supplied MetroPT-style benchmark CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def profile_csv(path: Path, chunk_size: int = 100_000) -> dict:
    """Profile a large CSV incrementally without retaining the full dataset in memory."""
    total = 0
    missing: pd.Series | None = None
    minimum: pd.Series | None = None
    maximum: pd.Series | None = None
    first_timestamp = last_timestamp = previous_timestamp = None
    interval_counts: dict[float, int] = {}
    columns: list[str] = []
    dtypes: dict[str, str] = {}
    raw_index_start = raw_index_end = None
    for chunk in pd.read_csv(path, chunksize=chunk_size, low_memory=False):
        total += len(chunk)
        columns = list(chunk.columns)
        dtypes = {name: str(dtype) for name, dtype in chunk.dtypes.items()}
        timestamps = pd.to_datetime(chunk["timestamp"], errors="coerce")
        first_timestamp = timestamps.min() if first_timestamp is None else first_timestamp
        last_timestamp = timestamps.max()
        missing = chunk.isna().sum() if missing is None else missing.add(chunk.isna().sum(), fill_value=0)
        numeric = chunk.select_dtypes(include="number")
        minimum = numeric.min() if minimum is None else pd.concat([minimum, numeric.min()], axis=1).min(axis=1)
        maximum = numeric.max() if maximum is None else pd.concat([maximum, numeric.max()], axis=1).max(axis=1)
        combined = pd.concat([previous_timestamp, timestamps], ignore_index=True) if previous_timestamp is not None else timestamps
        for interval, count in combined.diff().dropna().dt.total_seconds().value_counts().items():
            interval_counts[float(interval)] = interval_counts.get(float(interval), 0) + int(count)
        previous_timestamp = timestamps.iloc[[-1]]
        raw_index_start = chunk.iloc[0, 0] if raw_index_start is None else raw_index_start
        raw_index_end = chunk.iloc[-1, 0]
    return {
        "rows": total, "columns": columns, "dtypes": dtypes,
        "timestamp_start": str(first_timestamp), "timestamp_end": str(last_timestamp),
        "missing": missing.astype(int).to_dict() if missing is not None else {},
        "minimum": minimum.to_dict() if minimum is not None else {},
        "maximum": maximum.to_dict() if maximum is not None else {},
        "raw_index_start": raw_index_start, "raw_index_end": raw_index_end,
        "common_intervals_seconds": dict(sorted(interval_counts.items(), key=lambda item: item[1], reverse=True)[:10]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    print(profile_csv(args.path))
