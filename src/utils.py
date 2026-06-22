"""Small shared utilities."""

from __future__ import annotations
import pandas as pd


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a dataframe without its implicit pandas index."""
    return df.to_csv(index=False).encode("utf-8")
