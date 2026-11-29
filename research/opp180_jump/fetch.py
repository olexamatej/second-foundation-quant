"""GET-only monthly fetch of VM rounds r1/r2/r3 analysis CSVs (full window gives 'disk I/O error').
  .venv/bin/python -I research/opp180_jump/fetch.py   -> data/opp180_jump/<round>_<YYYY-MM>.csv
"""
import time, urllib.request
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/opp180_jump"
API = "http://10.77.42.1/dashboard/api/agent/v1/rounds/{r}/analysis?start={a}&end={b}&format=csv&fields={f}"
FIELDS = ",".join(["delivery_utc", "capacity_phase_mw", "market.spread_eur_mwh", "market.day_ahead_price_eur_mwh",
                   "forecasts.wind.forecasters_mw", "team.net_energy_mwh"])
ROUNDS = {"r1": ("2025-01-01", "2025-07-30"), "r2": ("2025-07-31", "2026-11-22"), "r3": ("2026-11-23", "2027-06-29")}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for r, (a0, b0) in ROUNDS.items():
        for a in pd.date_range(pd.Timestamp(a0).replace(day=1), b0, freq="MS"):
            a, b = max(a, pd.Timestamp(a0)), min(a + pd.offsets.MonthBegin(1), pd.Timestamp(b0))
            p = OUT / f"{r}_{a:%Y-%m}.csv"
            for i in range(4):
                try:
                    txt = urllib.request.urlopen(API.format(r=r, a=f"{a:%F}", b=f"{b:%F}", f=FIELDS), timeout=180).read().decode()
                    if txt.startswith("delivery_utc"):
                        p.write_text(txt); print(r, f"{a:%F}..{b:%F}", txt.count("\n") - 1, "rows"); break
                    print(r, a, "err", txt[:120])
                except Exception as e:  # noqa: BLE001
                    print(r, a, type(e).__name__, e)
                time.sleep(3)


if __name__ == "__main__":
    main()
