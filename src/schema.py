"""Schema constants and column-name normalization for MetroPT-style telemetry."""

from __future__ import annotations

import re

TIMESTAMP_COL = "timestamp"
RAW_INDEX_COLS = ["Unnamed: 0", "index", "Index", ""]
ANALOG_COLUMNS = [
    "TP2", "TP3", "H1", "DV_pressure", "Reservoirs", "Oil_temperature", "Motor_current",
]
DIGITAL_COLUMNS = [
    "COMP", "DV_eletric", "Towers", "MPG", "LPS", "Pressure_switch", "Oil_level", "Caudal_impulses",
]
REQUIRED_COLUMNS = [TIMESTAMP_COL] + ANALOG_COLUMNS + DIGITAL_COLUMNS

COLUMN_ALIASES = {
    "Timestamp": "timestamp", "datetime": "timestamp", "Datetime": "timestamp",
    "date": "timestamp", "Date": "timestamp", "time": "timestamp", "Time": "timestamp",
    "DV pressure": "DV_pressure", "DV Pressure": "DV_pressure",
    "Motor Current": "Motor_current", "Oil Temperature": "Oil_temperature",
    "DV electric": "DV_eletric", "DV eletric": "DV_eletric", "DV_electric": "DV_eletric",
    "Pressure Switch": "Pressure_switch", "Oil Level": "Oil_level",
    "Caudal Impulses": "Caudal_impulses", "TOWERS": "Towers",
}

ANALOG_RANGES = {
    "TP2": (-1.0, 12.0), "TP3": (0.0, 12.0), "H1": (-1.0, 12.0),
    "DV_pressure": (-1.0, 12.0), "Reservoirs": (0.0, 12.0),
    "Oil_temperature": (0.0, 120.0), "Motor_current": (-1.0, 15.0),
}


def canonical_column_name(name: object) -> str:
    """Return a canonical name for common MetroPT-style column variations."""
    value = str(name).strip()
    if value in COLUMN_ALIASES:
        return COLUMN_ALIASES[value]
    compact = re.sub(r"[\s_\-]+", "", value).lower()
    canonical = {re.sub(r"[\s_\-]+", "", c).lower(): c for c in REQUIRED_COLUMNS}
    canonical.update({re.sub(r"[\s_\-]+", "", k).lower(): v for k, v in COLUMN_ALIASES.items()})
    return canonical.get(compact, value)
