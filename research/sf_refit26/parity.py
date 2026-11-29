"""Frozen-model parity: the bot's own strategy_v2r.predict on rebuilt 2026 gate briefs vs the logged live Ŝ_v2r
(runs/live/v2rb_shat.jsonl, read-only), plus the cached frozen features (feats25 + sf_shadow feats) vs the same log.
  .venv/bin/python research/sf_refit26/parity.py          -> out_parity.txt"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sf60_refit2"), str(ROOT / "research/sf_shadow")]
from bot import strategy_v2r as v2r  # noqa: E402
import livedata as ld  # noqa: E402
import run as sh  # noqa: E402

lg = pd.DataFrame([json.loads(l) for l in open(ROOT / "runs/live/v2rb_shat.jsonl")])
lg["t"] = pd.to_datetime(lg.delivery_utc, utc=True); lg = lg.drop_duplicates("t", keep="last").set_index("t").s_hat
sp = sh.all_spreads()
days26 = sorted(d for d in lg.index.floor("D").unique() if d.year == 2026 and ld.feeds(d) is not None)
rng = np.random.default_rng(26)
sample = sorted(rng.choice(days26, size=min(40, len(days26)), replace=False))
res = []
for day in sample:
    p = v2r.predict(ld.brief(day), sh.masked(sp, day))
    if p is not None:
        res.append(p.set_index("delivery_utc").s_hat)
S = pd.concat(res); j = S.index.intersection(lg.index)
print(f"bot v2r.predict on rebuilt briefs, random 2026 sample: {len(res)} days / {len(j)} h "
      f"({min(sample).date()}..{max(sample).date()}), corr {np.corrcoef(S[j], lg[j])[0, 1]:.6f}, max|Δ| {np.abs(S[j] - lg[j]).max():.2e}")
F = pd.concat([pd.read_parquet(ROOT / "data/sf_mayjun/feats25.parquet"), pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")])
F = F[~F.index.duplicated(keep="last")]
for lab, sel in (("2025", F.index.year == 2025), ("2026", F.index.year == 2026)):
    k = F.index[sel].intersection(lg.index); d = (F.on[k] - lg[k]).abs()
    dd = d.groupby(k.floor("D")).max()
    print(f"cached frozen feats vs log {lab}: {dd.size} days / {k.size} h, corr {np.corrcoef(F.on[k], lg[k])[0, 1]:.6f}, "
          f"max|Δ| {d.max():.2e}, days with max|Δ|>1e-6: {(dd > 1e-6).sum()}")
    if (dd > 1e-6).any():
        print("   worst:", dd.sort_values().tail(5).round(3).to_dict())
