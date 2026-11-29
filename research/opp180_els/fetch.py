"""GET-only: VM rounds/r3/analysis by month -> data/opp180_els/r3_<start>.csv (git-ignored). Full window gives disk I/O error."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "data/opp180_els"; OUT.mkdir(parents=True, exist_ok=True)
B = "http://10.77.42.1/dashboard/api/agent/v1/rounds/r3/analysis?format=csv"
months = [("2026-11-23", "2026-11-30")] + [(f"{y}-{m:02d}-01", f"{y}-{m:02d}-{d}") for y, m, d in
          [(2026, 12, 31), (2027, 1, 31), (2027, 2, 28), (2027, 3, 31), (2027, 4, 30), (2027, 5, 31), (2027, 6, 30)]]
for a, b in months:
    f = OUT / f"r3_{a}.csv"
    r = subprocess.run(["curl", "-s", "-m", "300", f"{B}&start={a}&end={b}", "-o", str(f)])
    print(a, b, f.stat().st_size, open(f).read(80).replace("\n", " "))
