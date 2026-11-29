"""Logged traded Ŝ (runs/live/shat_final.jsonl) -> parquet for check.py --shat.

Under HB14 / β the passive-half anchor no longer inverts to Ŝ, so the monitor should use the logged values:
  .venv/bin/python -I research/sf_r6_180/shat_from_log.py            # writes research/sf_r6_180/out/shat_log.parquet
  .venv/bin/python -I research/sf_r6_180/check.py ... --shat research/sf_r6_180/out/shat_log.parquet
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "runs/live/shat_final.jsonl"
OUT = Path(__file__).resolve().parent / "out/shat_log.parquet"

rows = []
for line in SRC.read_text().splitlines():
    d = json.loads(line)
    rows += [(p, s) for p, s in zip(d["products"], d["s_hat"]) if s is not None]
df = pd.DataFrame(rows, columns=["delivery_utc", "s_final"])
df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
df = df.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
OUT.parent.mkdir(exist_ok=True)
df.to_parquet(OUT, index=False)
print(f"{len(df)} hours {df.delivery_utc.min():%Y-%m-%d}..{df.delivery_utc.max():%Y-%m-%d} -> {OUT}")
