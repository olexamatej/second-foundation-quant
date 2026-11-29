"""Diagnostic (not a gate, PREREG.md): the wind arm's Ŝ′ vs the frozen Ŝ′ and the logged traded Ŝ on the first settled
live 180 MW days (research/sf_r6_180 window 2026-11-23..12-02, hours 06–23). Reads /tmp/sfwind180/days.parquet (score.py)
and runs/live/shat_final.jsonl read-only. No API.
  live180.py > out_live180.txt"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_refit26"))
import cf  # noqa: E402
sh = cf.sh

LO, HI = "2026-11-23", "2026-12-02"
R = pd.read_parquet("/tmp/sfwind180/days.parquet")
R = R[(R.day >= LO) & (R.day <= HI)]
sp = sh.realised_spreads()
rows = []
for _, r in R.iterrows():
    for h in range(6, 24):
        t = pd.Timestamp(r.day, tz="UTC") + pd.Timedelta(hours=h)
        rows.append((t, r.frozen_S[h], r.wind_S[h], sp.get(t, np.nan)))
X = pd.DataFrame(rows, columns=["t", "frozen", "wind", "spread"]).set_index("t")
log = {}
for line in (ROOT / "runs/live/shat_final.jsonl").read_text().splitlines():
    d = json.loads(line)
    for p, s in zip(d["products"], d["s_hat"]):
        if s is not None:
            log[pd.Timestamp(p).tz_convert("UTC")] = s
X["logged"] = pd.Series(log).reindex(X.index)
X = X.dropna(subset=["spread"])
print(f"days {R.day.nunique()} ({R.day.min()}..{R.day.max()}), hours {len(X)}, logged Ŝ hours {X.logged.notna().sum()}")
for c in ("logged", "frozen", "wind"):
    y = X.dropna(subset=[c])
    print(f"  corr({c:6s} Ŝ′, spread) {np.corrcoef(y[c], y.spread)[0, 1]:+.3f}  hit {np.mean(np.sign(y[c]) == np.sign(y.spread)):.3f}  "
          f"mean|Ŝ′| {y[c].abs().mean():.1f}  (n {len(y)})")
print(f"  corr(ΔŜ = wind − frozen, spread − frozen) {np.corrcoef(X.wind - X.frozen, X.spread - X.frozen)[0, 1]:+.3f}; "
      f"mean ΔŜ {np.mean(X.wind - X.frozen):+.2f}, sd {np.std(X.wind - X.frozen):.2f}")
for c in ("px", "rc_0.02"):
    a, b = R[f"wind_b10_{c}"], R[f"frozen_b10_{c}"]
    if a.notna().any():
        d = a - b
        print(f"  β0.10 {c}: frozen {b.mean():+.0f}/d, wind {a.mean():+.0f}/d, Δ {d.mean():+.0f}/d (t {d.mean() / d.std() * np.sqrt(len(d.dropna())):+.2f}, n {d.notna().sum()})")
