"""Synthetic MetroPT-style wide telemetry generation with known QA issues."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .schema import ANALOG_COLUMNS, DIGITAL_COLUMNS, TIMESTAMP_COL


def generate_synthetic_metropt_telemetry(
    start_time: str = "2020-02-01 00:00:00", periods: int = 8640,
    freq: str = "10s", random_seed: int = 42, include_raw_index: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate plausible wide telemetry plus an issue ledger for QA demonstrations."""
    rng = np.random.default_rng(random_seed)
    periods = max(120, periods)
    timestamps = pd.date_range(start_time, periods=periods, freq=freq)
    samples = np.arange(periods)
    cycle = (samples // max(30, int(periods / 18))) % 3
    comp = (cycle > 0).astype(float)
    mpg = (cycle == 2).astype(float)
    transitions = np.r_[False, np.diff(comp) != 0]
    tp3 = 8.8 + 0.45 * np.sin(samples / 110) + rng.normal(0, 0.04, periods)
    reservoirs = tp3 - 0.06 + 0.06 * np.sin(samples / 170) + rng.normal(0, 0.025, periods)
    df = pd.DataFrame({
        TIMESTAMP_COL: timestamps,
        "TP2": np.where(comp == 1, 7.9 + rng.normal(0, .18, periods), rng.normal(0, .05, periods)),
        "TP3": tp3,
        "H1": np.clip(1.4 * comp + rng.normal(0, .14, periods) + .8 * transitions, 0, None),
        "DV_pressure": np.where(comp == 1, rng.normal(0, .06, periods), 1.2 + rng.normal(0, .15, periods)),
        "Reservoirs": reservoirs,
        "Oil_temperature": 50 + pd.Series(comp).rolling(160, min_periods=1).mean().to_numpy() * 20 + rng.normal(0, .25, periods),
        "Motor_current": np.where(comp == 0, rng.normal(.05, .025, periods), np.where(mpg == 1, rng.normal(7, .22, periods), rng.normal(4, .18, periods))),
        "COMP": comp, "DV_eletric": comp.copy(), "Towers": (samples // 600 % 2).astype(float),
        "MPG": mpg, "LPS": (comp == 0).astype(float), "Pressure_switch": (tp3 > 8.75).astype(float),
        "Oil_level": np.zeros(periods), "Caudal_impulses": mpg.copy(),
    })
    df.loc[transitions, "Motor_current"] = 9 + rng.normal(0, .2, transitions.sum())
    issues: list[dict] = []

    def add(issue_type: str, start: int, end: int, signal: str, severity: str, description: str) -> None:
        issues.append({"issue_id": len(issues) + 1, "timestamp": timestamps[start], "end_timestamp": timestamps[min(end, periods - 1)], "signal": signal, "issue_type": issue_type, "severity": severity, "description": description})

    # Keep injection positions safe for compact test datasets.
    def window(fraction: float, length: int) -> tuple[int, int]:
        start = min(max(5, int(periods * fraction)), periods - 2)
        return start, min(periods - 1, start + min(length, max(1, periods // 12)))

    a, b = window(.10, 4); df.loc[a:b, "TP2"] = np.nan; add("MISSING_ANALOG_READING", a, b, "TP2", "Medium", "Injected missing analog values.")
    a, b = window(.18, 90); df.loc[a:b, "H1"] = df.loc[a, "H1"]; add("FLATLINE", a, b, "H1", "Medium", "Injected flatline window.")
    a, _ = window(.28, 1); df.loc[a, "Oil_temperature"] = 160; add("OUT_OF_RANGE", a, a, "Oil_temperature", "High", "Injected temperature range violation.")
    a, _ = window(.36, 1); df.loc[a, "Motor_current"] = 22; add("SPIKE", a, a, "Motor_current", "High", "Injected abrupt analog spike.")
    a, b = window(.44, 90); df.loc[a:b, "TP3"] += rng.normal(0, 1.5, b-a+1); add("HIGH_NOISE_WINDOW", a, b, "TP3", "Medium", "Injected high-noise window.")
    a, b = window(.54, 90); df.loc[a:b, "MPG"] = 1; df.loc[a:b, "COMP"] = 1; df.loc[a:b, "Motor_current"] = .1; add("SIGNAL_INCONSISTENCY", a, b, "Motor_current/MPG", "Medium", "Injected load/current inconsistency.")
    a, _ = window(.64, 1); df.loc[a, "Oil_level"] = 2; add("INVALID_DIGITAL_STATE", a, a, "Oil_level", "Medium", "Injected invalid digital state.")
    a, _ = window(.70, 1); df.loc[a, TIMESTAMP_COL] = pd.NaT; add("MISSING_TIMESTAMP", a, a, TIMESTAMP_COL, "High", "Injected missing timestamp.")
    a, _ = window(.76, 1); source = max(0, a - 1); df.loc[a, TIMESTAMP_COL] = df.loc[source, TIMESTAMP_COL]; add("DUPLICATE_TIMESTAMP", a, a, TIMESTAMP_COL, "Medium", "Injected duplicate timestamp.")
    a, b = window(.84, 16); dropped_start = timestamps[a]; dropped_end = timestamps[b]; df = df.drop(index=np.arange(a, b + 1)).reset_index(drop=True); issues.append({"issue_id": len(issues)+1, "timestamp": dropped_start, "end_timestamp": dropped_end, "signal": TIMESTAMP_COL, "issue_type": "COMM_DROPOUT", "severity": "High", "description": "Injected continuous communication dropout."})
    if include_raw_index:
        df.insert(0, "Unnamed: 0", np.arange(len(df)) * int(pd.Timedelta(freq).total_seconds()))
    ordered = (["Unnamed: 0"] if include_raw_index else []) + [TIMESTAMP_COL] + ANALOG_COLUMNS + DIGITAL_COLUMNS
    return df[ordered], pd.DataFrame(issues)
