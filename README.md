# AquaLens 🐠
**Aquarium sensor analytics & anomaly detection**

A compact AI-assisted learning project exploring how sensor logs can be cleaned, analyzed and visualized with Python. AquaLens reads timestamped temperature, pH and TDS measurements from a CSV file, flags unusual departures using recent robust statistics, and generates a portable HTML report.

![Temperature chart from synthetic AquaLens demo](examples/temperature-preview.svg)

## Quick start

Requires **Python 3.10+**. No external libraries, accounts or live hardware.

```bash
python aqualens.py data/demo.csv --output report.html --synthetic
```

Open `report.html` in a web browser. For your own data, omit `--synthetic`:

```bash
python aqualens.py my_readings.csv --output my-report.html --window 8 --sensitivity 3.5
```

Try the [generated example report](examples/demo-report.html) by downloading and opening it locally. GitHub displays HTML source, not the interactive browser rendering.

## What it demonstrates

- **Data cleaning:** ISO timestamp parsing, UTC normalization, sorting, duplicate and nonfinite-value rejection, and missing-value handling.
- **Statistical anomaly detection:** rolling median and median absolute deviation (MAD), compared against previous observations rather than including the current observation in its own baseline.
- **Visualization:** three time-based SVG charts, anomaly markers, summary metrics and a detailed flag log in a standalone HTML report.
- **Reproducibility:** a seeded synthetic data generator and seven unit tests.

### Example input

```csv
timestamp,temperature_c,ph,tds_ppm
2026-12-01T00:00:00+00:00,25.31,7.17,208.7
2026-12-01T01:00:00+00:00,25.23,,211.1
```

Blank numeric fields represent missing data; the header is required. Naive timestamps are interpreted as UTC, and timezone-aware timestamps are normalized to UTC. Input timestamps must be unique.

## How it works

```text
CSV → validate and sort → rolling baseline + MAD → anomalous observations → HTML / SVG report
```

For each metric and each timestamp, inspect up to the prior 8 rows (at least 5 valid readings). Compute the median, then the median of absolute deviations from it (MAD). Flag the current value when its absolute difference from the median exceeds the larger of a small numerical noise floor and 3.5 × 1.4826 × MAD. A zero MAD is handled by the noise floor. The window and sensitivity are configurable.

The shipped dataset contains 48 **synthetic** hourly readings with three deliberately injected spikes (temperature, pH and TDS) and one missing pH value. Running the default analysis flags all three injected readings. This is a demonstration on engineered sample data, not a measured real-world accuracy claim.

Run tests:

```bash
python -m unittest discover -s tests -v
```

## Scope & limitations

A flag indicates an unusual value compared with recent observations. It does **not** establish a safe water range, diagnose animal health, predict future conditions or control equipment. Sustained shifts, sensor errors, sparse observations and window/sensitivity settings affect results. The noise floors exist only to avoid spurious alerts from a zero MAD, not as animal-care thresholds. No actual telemetry or credentials are included.

This project was created with ChatGPT assistance as a small educational portfolio project; review the code and experiment with the settings to understand the method before discussing it in interviews.

## Project structure

```text
aqualens.py                CSV parser, anomaly detector, HTML report generator
data/generate_demo.py      Repeatable synthetic data generator
data/demo.csv              48 synthetic readings
examples/demo-report.html  Generated report (open locally)
examples/temperature-preview.svg  Actual chart from the demo
tests/test_aqualens.py     Seven automated tests
```
