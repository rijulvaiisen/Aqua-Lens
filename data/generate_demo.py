"""Generate a deterministic synthetic demo, not real aquarium telemetry."""
import csv, random
from datetime import datetime, timezone, timedelta
from pathlib import Path
rng=random.Random(42)
target=Path(__file__).with_name("demo.csv")
start=datetime(2026,12,1,tzinfo=timezone.utc)
with target.open("w",newline="",encoding="utf-8") as f:
    writer=csv.writer(f)
    writer.writerow(["timestamp","temperature_c","ph","tds_ppm"])
    for i in range(48):
        temp=25.3+rng.uniform(-.12,.12)
        ph=7.2+rng.uniform(-.035,.035)
        tds=210+rng.uniform(-3,3)
        if i==14: temp+=2.0
        if i==26: ph-=.5
        if i==36: tds+=85
        writer.writerow([(start+timedelta(hours=i)).isoformat(),f"{temp:.2f}", "" if i==19 else f"{ph:.2f}",f"{tds:.1f}"])
print("Created synthetic demo.csv")
