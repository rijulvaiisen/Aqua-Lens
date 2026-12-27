"""AquaLens: transparent statistical screening for aquarium sensor CSV logs."""
from __future__ import annotations
import argparse
import csv
import html
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import median, mean
from dataclasses import dataclass

# Minimum deviation is a numerical noise floor, NOT a safe aquarium limit.
METRICS = {
    "temperature_c": ("Temperature", "°C", 0.25),
    "ph": ("pH", "pH", 0.08),
    "tds_ppm": ("TDS", "ppm", 10.0),
}

@dataclass(frozen=True)
class Reading:
    timestamp: datetime
    values: dict[str, float | None]

@dataclass(frozen=True)
class Flag:
    timestamp: datetime
    metric: str
    value: float
    baseline: float
    deviation: float
    threshold: float

def load_csv(path: Path) -> list[Reading]:
    """Read and sort timestamps. Blank numeric readings stay missing."""
    readings = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"timestamp", *METRICS}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Required columns: timestamp, " + ", ".join(METRICS))
        for line, row in enumerate(reader, 2):
            try:
                timestamp = datetime.fromisoformat(row["timestamp"].strip().replace("Z", "+00:00"))
                timestamp = timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp.astimezone(timezone.utc)
                if timestamp in seen:
                    raise ValueError("duplicate timestamp")
                values = {}
                for key in METRICS:
                    raw = (row[key] or "").strip()
                    val = float(raw) if raw else None
                    if val is not None and not math.isfinite(val):
                        raise ValueError(f"{key} must be finite")
                    values[key] = val
                readings.append(Reading(timestamp, values))
                seen.add(timestamp)
            except (ValueError, AttributeError, TypeError) as exc:
                raise ValueError(f"CSV line {line}: {exc}") from exc
    if not readings:
        raise ValueError("CSV contains no readings")
    return sorted(readings, key=lambda item: item.timestamp)

def detect_anomalies(readings: list[Reading], window: int = 8, sensitivity: float = 3.5) -> list[Flag]:
    """Compare each value to its preceding window using median and MAD.
    The current reading never contributes to its own baseline.
    Missing observations do not contribute; at least five are required.
    """
    if window < 5 or not math.isfinite(sensitivity) or sensitivity <= 0:
        raise ValueError("window must be >= 5 and sensitivity must be finite and > 0")
    flags = []
    for key, (_, _, noise_floor) in METRICS.items():
        for i, reading in enumerate(readings):
            value = reading.values[key]
            baseline_values = [r.values[key] for r in readings[max(0, i-window):i] if r.values[key] is not None]
            if value is None or len(baseline_values) < 5:
                continue
            base = median(baseline_values)
            mad = median(abs(v - base) for v in baseline_values)
            threshold = max(noise_floor, sensitivity * 1.4826 * mad)
            deviation = abs(value - base)
            if deviation > threshold:
                flags.append(Flag(reading.timestamp, key, value, base, deviation, threshold))
    return sorted(flags, key=lambda flag: (flag.timestamp, flag.metric))

def summarize(readings: list[Reading], flags: list[Flag]) -> dict:
    result = {}
    for key in METRICS:
        vals = [r.values[key] for r in readings if r.values[key] is not None]
        result[key] = {
            "mean": mean(vals) if vals else None,
            "min": min(vals) if vals else None,
            "max": max(vals) if vals else None,
            "missing": len(readings) - len(vals),
            "flags": sum(f.metric == key for f in flags),
        }
    return result

def fmt(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}".rstrip("0").rstrip(".")

def label(timestamp: datetime) -> str:
    return timestamp.strftime("%d %b %H:%M UTC")

def graph(readings: list[Reading], flags: list[Flag], key: str) -> str:
    """Self-contained SVG; gaps break the line. X is elapsed time."""
    width, height = 680, 210
    left, right, top, bottom = 60, 22, 18, 38
    valid = [r.values[key] for r in readings if r.values[key] is not None]
    if not valid:
        return '<div class="empty">No numeric readings to display.</div>'
    lo, hi = min(valid), max(valid)
    pad = max((hi-lo)*0.15, METRICS[key][2])
    lo, hi = lo-pad, hi+pad
    first, last = readings[0].timestamp, readings[-1].timestamp
    duration = max(1.0, (last-first).total_seconds())
    x = lambda ts: left + (ts-first).total_seconds()/duration*(width-left-right)
    y = lambda value: top+(hi-value)/(hi-lo)*(height-top-bottom)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{METRICS[key][0]} trend with flagged observations" xmlns="http://www.w3.org/2000/svg">']
    for i in range(5):
        value = hi - (hi-lo)*i/4
        yy = y(value)
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{width-right}" y2="{yy:.1f}" stroke="#20343e"/>')
        parts.append(f'<text x="{left-9}" y="{yy+4:.1f}" fill="#9bb2bc" font-size="11" text-anchor="end">{fmt(value)}</text>')
    paths, segment = [], []
    for reading in readings:
        val = reading.values[key]
        if val is None:
            if segment: paths.append(segment)
            segment = []
        else:
            segment.append(f"{x(reading.timestamp):.1f},{y(val):.1f}")
    if segment: paths.append(segment)
    for points in paths:
        parts.append(f'<polyline points="{" ".join(points)}" stroke="#49d6b4" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
        if len(points)==1:
            xx,yy=points[0].split(",")
            parts.append(f'<circle cx="{xx}" cy="{yy}" r="3" fill="#49d6b4"/>')
    for flag in (f for f in flags if f.metric == key):
        parts.append(f'<circle cx="{x(flag.timestamp):.1f}" cy="{y(flag.value):.1f}" r="6" fill="#ff9d75" stroke="#111d24" stroke-width="2"><title>{label(flag.timestamp)}: {fmt(flag.value)}; baseline {fmt(flag.baseline)}</title></circle>')
    for xx,ts,anchor in ((left,first,"start"),(width-right,last,"end")):
        parts.append(f'<text x="{xx}" y="{height-12}" font-size="11" fill="#9bb2bc" text-anchor="{anchor}">{label(ts)}</text>')
    parts.append('</svg>')
    return "".join(parts)

CSS = """
:root{color-scheme:dark;--bg:#0b151d;--panel:#12232d;--line:#28404d;--text:#e8f7f8;--muted:#a4bec7;--accent:#49d6b4;--warn:#ff9d75}
*{box-sizing:border-box}body{margin:0;background:var(--bg);font:15px system-ui,sans-serif;color:var(--text)}
main{max-width:1060px;margin:auto;padding:32px 24px 56px}header{display:flex;gap:16px;justify-content:space-between;align-items:end;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:20px}
.eyebrow{color:var(--accent);font:700 12px monospace;letter-spacing:.15em;text-transform:uppercase}
h1{font-size:clamp(34px,6vw,52px);letter-spacing:-.055em;margin:8px 0}h2{font-size:18px;margin:0 0 12px}
p,small{color:var(--muted);line-height:1.55}p{margin:.4rem 0}.pill{border:1px solid var(--line);border-radius:24px;padding:9px 14px;color:var(--accent)}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}.card,.chart,section{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px}
.card b{display:block;font-size:31px;letter-spacing:-.04em;margin:4px 0;color:var(--accent)}.card:last-child b{color:var(--warn)}
.chart{margin:12px 0}.chart-head{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}svg{width:100%;display:block}svg text{font-family:system-ui,sans-serif}
section{margin-top:18px;overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}th,td{text-align:left;border-bottom:1px solid var(--line);padding:13px 10px;font-size:13px}th{color:var(--muted);font-size:11px;letter-spacing:.05em;text-transform:uppercase}td.flag{color:var(--warn);font-weight:700}
.empty{padding:28px;color:var(--muted)}footer{margin-top:22px;color:var(--muted);font-size:12px}
@media(max-width:600px){main{padding:20px 12px 32px}.grid{grid-template-columns:1fr}.card b{font-size:27px}}
"""
def write_report(readings: list[Reading], flags: list[Flag], output: Path, source_name: str, window: int, sensitivity: float, synthetic: bool = False) -> None:
    summaries=summarize(readings,flags)
    missing=sum(s["missing"] for s in summaries.values())
    source_label="SYNTHETIC DEMO" if synthetic else "LOCAL CSV ANALYSIS"
    cards="".join(f'<div class="card"><small>{title}</small><b>{value}</b><small>{detail}</small></div>' for title,value,detail in [
        ("Rows",len(readings),"Timestamped observations"),("Missing values",missing,"Blank sensor readings"),("Flagged readings",len(flags),"Statistical departures, not diagnoses")])
    plots=[]
    for key,(title,unit,_) in METRICS.items():
        s=summaries[key]
        plots.append(f'<div class="chart"><div class="chart-head"><h2>{title} <small>· {unit}</small></h2><small>Mean {fmt(s["mean"])} · {s["flags"]} flagged · {s["missing"]} missing</small></div>{graph(readings,flags,key)}</div>')
    rows="".join(f'<tr><td>{label(f.timestamp)}</td><td>{METRICS[f.metric][0]}</td><td class="flag">{fmt(f.value)}</td><td>{fmt(f.baseline)}</td><td>{fmt(f.deviation)}</td><td>{fmt(f.threshold)}</td></tr>' for f in flags)
    rows=rows or '<tr><td colspan="6">No departures met the selected statistical threshold.</td></tr>'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AquaLens report</title><style>{CSS}</style>
<main><header><div><div class="eyebrow">AQUALENS / SENSOR ANALYTICS</div><h1>Aquarium log explorer</h1><p>{html.escape(source_name)} · {label(readings[0].timestamp)} to {label(readings[-1].timestamp)}</p></div><span class="pill">{source_label}</span></header>
<div class="grid">{cards}</div><div class="eyebrow">Signal trends • orange = flagged</div>{"".join(plots)}
<section><h2>Anomaly log</h2><table><thead><tr><th>Timestamp</th><th>Metric</th><th>Observed</th><th>Median</th><th>Deviation</th><th>Threshold</th></tr></thead><tbody>{rows}</tbody></table></section>
<footer>Method: prior {window} rows, minimum 5 valid observations, threshold max(noise floor, {sensitivity:g} × 1.4826 × MAD). Flags show deviation from recent observations, not safe aquarium ranges or evidence of a biological problem. Data stays local; no internet or hardware connection required.</footer></main></html>""",encoding="utf-8")

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--output",type=Path,default=Path("report.html"))
    parser.add_argument("--window",type=int,default=8)
    parser.add_argument("--sensitivity",type=float,default=3.5)
    parser.add_argument("--synthetic",action="store_true",help="Label a generated demonstration dataset")
    args=parser.parse_args()
    try:
        readings=load_csv(args.input)
        flags=detect_anomalies(readings,args.window,args.sensitivity)
        write_report(readings,flags,args.output,args.input.name,args.window,args.sensitivity,args.synthetic)
    except (OSError,ValueError) as err:
        parser.error(str(err))
    print(f"{len(readings)} rows | {len(flags)} flagged readings | Report: {args.output}")

if __name__=="__main__":
    main()
