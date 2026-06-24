# TelemetryQA

**A data-quality gate for industrial time-series telemetry.**

TelemetryQA is a Streamlit application for assessing whether wide-format industrial telemetry is ready for reporting, dashboards, engineering analysis, and downstream data workflows. It standardizes MetroPT-style CSV files, highlights quality concerns, visualizes signal health, and exports an engineering-ready review package.

> TelemetryQA evaluates data quality and statistical review signals. It does not diagnose equipment faults or predict asset failure.

## Highlights

- Validates expected telemetry fields and normalizes common column aliases.
- Checks timestamps, missing values, duplicate records, conversion failures, binary encodings, and engineering-range violations.
- Treats timestamp continuity according to the intended use: historical reporting or continuous telemetry.
- Visualizes analog and digital trends, issue counts, signal health, and anomaly timelines.
- Exports cleaned telemetry, issue findings, anomaly candidates, and a concise engineering report.
- Includes reproducible sample data and automated test coverage for the core pipeline.

## Workflow

```text
CSV input
  -> schema normalization and validation
  -> timestamp, completeness, range, duplicate, and encoding checks
  -> optional signal-behaviour and relationship checks
  -> statistical anomaly review
  -> readiness score, dashboard, and exports
```

## Supported Data

The application expects one timestamped sample per row. The canonical schema is:

| Category | Fields |
| --- | --- |
| Timestamp | `timestamp` |
| Analog | `TP2`, `TP3`, `H1`, `DV_pressure`, `Reservoirs`, `Oil_temperature`, `Motor_current` |
| Digital | `COMP`, `DV_eletric`, `Towers`, `MPG`, `LPS`, `Pressure_switch`, `Oil_level`, `Caudal_impulses` |

If an `Unnamed: 0` field is supplied with `timestamp`, TelemetryQA preserves it as `raw_index`; it is never treated as time.

## Getting Started

### Prerequisites

- Python 3.10 or later
- `pip`

### Installation

```bash
git clone git@github.com:SyedAaraiz0050/TelemetryQA.git
cd TelemetryQA
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

Install dependencies and launch the application:

```bash
pip install -r requirements.txt
streamlit run app.py
```

Streamlit prints a local address, typically `http://localhost:8501`.

## Readiness Logic

The readiness score indicates whether the data is suitable for the selected use; it is not an equipment-health score.

- **Historical reporting or intermittent telemetry:** Timestamp discontinuities are retained for traceability but do not lower the readiness score. Historical exports may intentionally omit inactive, unarchived, or segmented intervals.
- **Continuous telemetry required:** Timestamp discontinuities are treated as communication gaps and lower the readiness score.
- **Optional signal checks:** Flatline, local-spike, high-noise, and cross-signal relationship checks are disabled by default because their interpretation depends on controller-specific semantics and operating modes.

## Included Data

| File | Purpose |
| --- | --- |
| `data/sample_metropt_style_telemetry.csv` | Compact synthetic data for a quick demonstration. |
| `data/ground_truth_issues.csv` | Expected issue ledger for validation. |
| `data/metropt_benchmark_subset_50mb.csv` | Public-format benchmark subset for upload testing. |

The original benchmark file is intentionally not stored in the repository because it exceeds GitHub's standard file-size limit. It can still be loaded locally or through the application upload control.

## Testing

Run the automated test suite with:

```bash
python -m pytest -q
```

The test suite covers schema aliases, timestamp and raw-index handling, generated sample data, quality rules, scoring, reporting, anomaly output, realistic CSV fixtures, and a 60,000-row pipeline check.

## Project Scope

TelemetryQA uses MetroPT-style fields as a realistic public benchmark format. It is a general industrial telemetry quality and anomaly-review application and does not contain proprietary product logic.
