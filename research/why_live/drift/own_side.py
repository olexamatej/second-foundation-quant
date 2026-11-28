"""Own live fills by side (last revision per day) from runs/live/pnl.jsonl: is losing PnL concentrated in shorts on positive-spread days?"""
import json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[3]
rows = {}
for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
    r = json.loads(line); rows[r["day"]] = r
H = []
for d, r in rows.items():
    for h in r["hours"]:
        H.append(dict(day=d, strat=r["strategy"], side=h["side"], mw=h["filled"], spread=h["realised"] - h["da"], pnl=h["pnl"]))
H = pd.DataFrame(H); H["half"] = (H.day >= "2025-01-22").map({False: "Jan01-21", True: "Jan22-Feb12"})
print(H.groupby(["half", "side"]).agg(n=("pnl", "size"), mwh=("mw", "sum"), pnl=("pnl", "sum"), mean_spread=("spread", "mean")).round(1))
print("total", round(H.pnl.sum()), "by strat", H.groupby("strat").pnl.sum().round().to_dict())
d = pd.DataFrame(rows.values())[["day", "strategy", "pnl_eur"]]
print(d.assign(half=(d.day >= "2025-01-22")).groupby("half").pnl_eur.agg(["sum", "mean"]).round())
