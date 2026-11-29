"""History sign check: H13 ladder (cap 60, n 10, hours 06-23) from the walk-forward v2rb frame, anchor d_hat + d_bias
(BASE) vs per-hour-bias arms, cleared on data/history DA curves (we are not in them), realised' = real − K·net.
Output out/reclear_hist.txt."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf_r5_nh")); sys.path.insert(0, str(HERE))
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from prep import book  # noqa: E402
from common import biases, shifts, ARMS, KS, stats, blk  # noqa: E402
h = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet")
h["t"] = pd.to_datetime(h.delivery_utc, utc=True); h = h.set_index("t")
r = (h.da - h.d_hat).dropna()
days = sorted(h.loc["2023-07-01":].day.unique())
BI = biases(r, days)
C = load_curves(next((ROOT / "data/history").iterdir()))
rec, mism = [], []
for t, x in h.loc["2023-07-01":].iterrows():
    if t.hour < 6 or not (np.isfinite(x.s_hat) and np.isfinite(x.d_hat)) or x.s_hat == 0 or t not in C:
        continue
    B = BI[x.day]; mism.append(abs(x.d_bias - B["g7"]) if np.isfinite(B["g7"]) else np.nan)
    ok = x.d_bias != 0 and np.isfinite(B["g7"]) and abs(x.d_bias - B["g7"]) < 1.0
    sgn = 1.0 if x.s_hat > 0 else -1.0
    sft = shifts(B, t.hour, sgn) if ok else {a: 0.0 for a in ARMS}
    p, S, D = C[t]; d0 = x.d_hat + x.d_bias
    row = dict(t=t, day=x.day, hour=t.hour, blk=blk(t.hour), sgn=sgn, used=ok, **{f"sh_{a}": v for a, v in sft.items()})
    for name, s_ in [("BASE", 0.0)] + [(a, sft[a]) for a in ARMS]:
        bk = book(x.s_hat, d0 + s_, 13.0)
        _, pc, fb = clear_book(p, S, D, bk)
        net = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb))); q = sum(o[2] for o in bk)
        row[f"{name}_net"] = net; row[f"{name}_q"] = q
        for k in KS:
            row[f"{name}@{k}"] = net * (x.realised - k * net - pc)
    rec.append(row)
R = pd.DataFrame(rec); U = R[R.used]
out = [f"hours {len(R)} (used {len(U)}), days {R.day.nunique()} ({R.day.min()}..{R.day.max()}); |d_bias − g7| median {np.nanmedian(mism):.3f}",
       "mean |shift| on used hours: " + ", ".join(f"{a} {U[f'sh_{a}'].abs().mean():.1f}" for a in ARMS)]
fr = [U.assign(f=U[f"{n}_net"].abs()).groupby(["blk", "sgn"]).apply(lambda z: z.f.sum() / z[f"{n}_q"].sum(), include_groups=False).rename(n) for n in ("BASE",) + ARMS]
out.append("fill rate by block × side:\n" + pd.concat(fr, axis=1).round(2).to_string())
daily = R.groupby("day")[[c for c in R.columns if "@" in c]].sum()
dd = sorted(daily.index); mid = dd[len(dd) // 2]
for lab, D in (("all", daily), (f"H1 <{mid}", daily[daily.index < mid]), (f"H2 ≥{mid}", daily[daily.index >= mid])):
    for a in ARMS:
        for k in KS:
            st = stats(D, a, k)
            out.append(f"{lab:14s} {a:6s} K{k}: n {st['n']} BASE {st['base']:,.0f}/d Δ {st['d']:+,.0f}/d t {st['t']:+.2f} ex5 {st['ex5']:+,.0f} months +{st['mp']}/−{st['mm']}")
for a in ARMS:
    x = daily[f"{a}@0.02"] - daily["BASE@0.02"]
    out.append(f"months {a} @0.02: " + ", ".join(f"{m} {v:+,.0f}" for m, v in x.groupby(x.index.str[:7]).sum().items()))
R.to_csv(HERE / "out/reclear_hist.csv", index=False)
(HERE / "out/reclear_hist.txt").write_text("\n".join(out)); print("\n".join(out))
