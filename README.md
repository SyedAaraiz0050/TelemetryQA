# TelemetryQA

**Data Quality Gate for Industrial Time-Series Telemetry**

TelemetryQA is a local Streamlit application for checking whether industrial wide-format telemetry is suitable for downstream reporting, dashboards, continuous analysis, and engineering review. It accepts MetroPT-style CSV files, standardizes their schema, identifies data-quality concerns, presents signal-health charts, and exports a concise engineering report.

## What the Application Does

TelemetryQA works as a pre-analysis quality gate. It answers practical questions such as:

- Does the file have the expected telemetry fields?
- Is the timestamp usable and consistently ordered?
- Are samples missing, duplicated, or outside expected engineering bounds?
- Are binary controller fields encoded as valid `0`/`1` values?
- Are there data continuity concerns that matter for the intended use?
- Which records should an engineer review before using the data downstream?

The application reports data-quality and statistical-review findings. It does not diagnose equipment faults or predict physical asset failure.

## Core Workflow

```text
CSV or generated sample
        ↓
Column normalization and schema validation
        ↓
Timestamp, completeness, range, duplicate, and encoding checks
        ↓
Optional signal-behavior and relationship checks
        ↓
Statistical anomaly review for analog signals
        ↓
Readiness score, dashboard, CSV exports, and Markdown report
```

## Features

- Generate reproducible MetroPT-style samples for a fast demo.
- Upload a MetroPT-style CSV, including files with a blank/`Unnamed: 0` raw-index column.
- Load a local public benchmark when it is available.
- Normalize common column aliases such as `Motor Current`, `DV electric`, and `Pressure Switch`.
- Check missing timestamps, duplicate timestamps, complete duplicate records, timestamp ordering, missing analog values, invalid binary states, type-conversion failures, and analog range violations.
- Select whether timestamp continuity is required for the intended use.
- Display analog and digital trends, issue counts, signal health, and anomaly timelines.
- Export cleaned telemetry, issue findings, anomaly candidates, and an engineering report.

## Readiness Logic

The readiness score is a transparent data-use indicator, not an equipment-health score.

### Default: historical reporting or intermittent telemetry

For historical dashboards and reporting, timestamp discontinuities are displayed for traceability but are not scored as failures. Historical exports may intentionally omit inactive, unarchived, or segmented intervals.

### Continuous telemetry required

For a use case that requires uninterrupted cadence, such as continuous modeling or time-aligned integration, select **Continuous telemetry required** in the sidebar. Timestamp discontinuities are then treated as communication gaps and lower the readiness score.

### Optional checks

Signal flatline, local spike, high-noise, and cross-signal relationship checks are disabled by default. They depend on controller-specific meanings and normal operating modes. Enable them only when the source-system semantics are known.

## Supported Data Shape

The application expects one timestamped sample per row. Canonical fields are:

| Category | Columns |
|---|---|
| Timestamp | `timestamp` |
| Analog | `TP2`, `TP3`, `H1`, `DV_pressure`, `Reservoirs`, `Oil_temperature`, `Motor_current` |
| Digital | `COMP`, `DV_eletric`, `Towers`, `MPG`, `LPS`, `Pressure_switch`, `Oil_level`, `Caudal_impulses` |

If `Unnamed: 0` exists alongside `timestamp`, it is retained as `raw_index` and is never used as time.

## Run Locally

### 1. Clone the repository

```bash
git clone git@github.com:SyedAaraiz0050/TelemetryQA.git
cd TelemetryQA
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Start the application

```bash
streamlit run app.py
```

Open the local address printed by Streamlit, usually `http://localhost:8501`.

## Demo Data

The repository includes:

- `data/sample_metropt_style_telemetry.csv` — compact synthetic sample.
- `data/ground_truth_issues.csv` — known synthetic issue ledger.
- `data/metropt_benchmark_subset_50mb.csv` — public-format benchmark subset suitable for upload testing.

The original public source file is intentionally kept local because its size exceeds GitHub's standard per-file limit. The application can still load it from a local path or through the upload control.

## Large Files

The included Streamlit configuration permits uploads up to 512 MB. For very large files, use **Fast demo: first 50,000 rows** for a quick walkthrough, or use the full selected range when sufficient memory and processing time are available.

Charts are downsampled for responsiveness while preserving rows associated with findings and anomaly candidates. Core quality checks operate on the selected analysis range.

## Testing

Run the automated checks with:

```bash
python -m pytest -q
```

The suite covers schema alias handling, the raw-index/timestamp distinction, generated data, quality rules, scoring, reporting, anomaly output, a real-style CSV fixture, and a 60,000-row pipeline check.

## Project Boundary

TelemetryQA is a generic industrial telemetry quality and anomaly-review application. MetroPT-style fields are used as a realistic public benchmark format. The application does not contain proprietary product logic and does not make equipment-diagnosis claims.
