"""Linear proxy of the asymmetric day-mean grid (PREREG.md) on the 2023-24 archive, r1, r2 and the full r3 CSV.
Book = gate-known master target: day q0 = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180), night q0 = clip(40*z, +-180).
S: r1 deep_audit shat_full (s_final), r2/r3 base.parquet rebuilt by prep.py into /tmp/sf_asym/h (pre-tilt); archive S=0.
Score per hour: q*(y + K*q_us - K*q) (own logged impact removed). Increment = candidate - q0, paired per day.
  .venv/bin/python -I research/sell_asym/proxy.py > research/sell_asym/out_proxy.txt
"""
import glob, importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)


def vm_csv(fs):
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    if "realised_available" in df:
        df = df[df.realised_available.astype(str).isin(["1", "True", "true"])]
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True), "y": df["market.spread_eur_mwh"].astype(float),
                         "wmean": W.mean(1), "q_us": df["team.net_energy_mwh"].astype(float).fillna(0.0)})


m = pd.concat([ev.load_archive(), vm_csv(sorted(glob.glob(str(ROOT / "data/opp180_jump/r[12]_*.csv")))),
               vm_csv(["/tmp/sf_r3x/data/r3.csv"])], ignore_index=True)
m = m.dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
key = m.set_index(["day", "h"]).wmean
z = {}
for d in m.day.unique():
    prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
    a, b = key.get((d, 0)), key.get((prev, 23))
    z[d] = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
m["z"] = m.day.map(z)
P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
SH = {}
for d0 in pd.to_datetime(m.day.unique()):
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d0] = w_.mean() if len(w_) >= 7 else None
m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
              else 0.0 for d, h in zip(m.day, m.h)]
B = pd.read_parquet("/tmp/sf_asym/h/base.parquet")[["t", "S"]].drop_duplicates("t", keep="last")
H1 = pd.read_parquet(ROOT / "research/deep_audit/r4_E2/out/shat_full.parquet").rename(columns={"delivery_utc": "t"})[["t", "s_final"]]
m = m.merge(B, on="t", how="left").merge(H1, on="t", how="left")
m["S"] = np.where(m.t < pd.Timestamp("2025-07-31", tz="UTC"), m.s_final, m.S)
m["S"] = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and np.isfinite(g.z.iloc[0]))
m = m[m.day.isin(ok[ok].index)].reset_index(drop=True)
print(f"days {m.day.nunique()}: {m.day.min()}..{m.day.max()}  (settled r3.csv)")

q0 = ev.book(m, 80, 40)
qbar = pd.Series(q0).groupby(m.day.to_numpy()).transform("mean").to_numpy()


def shift(f):
    return np.clip(q0 - (qbar - f(qbar)), -180, 180)


C = {
    "A1 LCAP20": shift(lambda b: np.minimum(b, 20)),
    "A2 LCAP0": shift(lambda b: np.minimum(b, 0)),
    "A3 LSH50": shift(lambda b: np.where(b > 0, 0.5 * b, b)),
    "A4 SSH50": shift(lambda b: np.where(b < 0, 0.5 * b, b)),
    "A5 SYM50": shift(lambda b: 0.5 * b),
    "A6 BUYCAP90": np.minimum(q0, 90),
    "A7 BUY75": np.where(q0 > 0, 0.75 * q0, q0),
    "A8 SYMCAP20": shift(lambda b: np.clip(b, -20, 20)),
}
dd = pd.DataFrame({"day": m.day, "qbar": qbar}).groupby("day").first()
PER = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("HIST arch+r1+r2", "2023-01-01", "2026-11-23"),
       ("r3 11-23..04-04", "2026-11-23", "2027-04-05"), ("r3 04-05..06-30", "2027-04-05", "2027-07-01"),
       ("r3 OOS 07-01..07-30", "2027-07-01", "2027-07-31"), ("r3 OOS 07-31..", "2027-07-31", "9999"), ("R3 all", "2026-11-23", "9999")]
for p, a, b in PER:
    s = dd[(dd.index >= a) & (dd.index < b)].qbar
    print(f"  qbar {p:20s} n{len(s):4d} mean{s.mean():+6.1f} sd{s.std():5.1f} share>0 {np.mean(s > 0):.2f} share>20 {np.mean(s > 20):.2f}")
kz = pd.read_parquet("/tmp/sf_asym/kz_days.parquet").set_index("day").regime
for K in (0.0195, 0.03):
    print(f"\n===== K {K}   (Δ €/day vs master target book; ex5 = drop 5 best days)")
    base = ev.day_pnl(m, q0, K)
    for p, a, b in PER:
        x = base[(base.index >= a) & (base.index < b)]
        print(f"  base {p:20s} {ev.fmt(ev.stat(x))}")
    for n, q in C.items():
        d = ev.day_pnl(m, q, K) - base
        print(f"--- {n}")
        for p, a, b in PER:
            x = d[(d.index >= a) & (d.index < b)]
            print(f"  {p:20s} n{len(x):4d} {ev.fmt(ev.stat(x))}")
        r3 = d[d.index >= "2025-01-01"]
        rg = kz.reindex(r3.index)
        print("  by krejzac regime (2025+): " + " ".join(f"{g}:{r3[rg == g].mean():+.0f}(n{(rg == g).sum()})" for g in ("one_sided_sell", "one_sided_buy", "mixed")))
