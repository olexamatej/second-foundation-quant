"""Round 2 linear proxy of the PREREG_R2 grid (B1-B7) on the 2023-24 archive, r1, r2 and the full r3 mirror CSV to 12-11.
Book = gate-known master target: day q0 = clip(0.641*S + 2*shape14 + 80*z*w(h), +-180), night q0 = clip(40*z, +-180).
S: r1/archive deep_audit shat_full (s_final), r2/r3 /tmp/sell_asym2/base.parquet (pre-tilt, to 09-21); S = 0 after.
Score per hour: q*(y + K*q_us - K*q). Increment = candidate - q0, paired per day. Also writes the per-day shift
Delta_c = qbar - f_c(qbar) for the re-clear (/tmp/sell_asym2/delta.parquet).
  .venv/bin/python -I research/sell_asym/r2_proxy.py > research/sell_asym/out_r2_proxy.txt
"""
import glob, importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_asym2")
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)


def vm_csv(fs):
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    if "realised_available" in df:
        df = df[df.realised_available.astype(str).isin(["1", "True", "true"])]
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True), "y": pd.to_numeric(df["market.spread_eur_mwh"], errors="coerce"),
                         "wmean": W.mean(1), "q_us": pd.to_numeric(df["team.net_energy_mwh"], errors="coerce").fillna(0.0)})


m = pd.concat([ev.load_archive(), vm_csv(sorted(glob.glob(str(ROOT / "data/opp180_jump/r[12]_*.csv")))),
               vm_csv([ROOT / "data/mirror/r3.csv"])], ignore_index=True)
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
Rr = P.sub(P.mean(axis=1), axis=0)[P.notna().sum(axis=1) >= 20]
SH = {}
for d0 in pd.to_datetime(m.day.unique()):
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d0] = w_.mean() if len(w_) >= 7 else None
m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
              else 0.0 for d, h in zip(m.day, m.h)]
B = pd.read_parquet(TMP / "base.parquet")[["t", "S"]].drop_duplicates("t", keep="last")
H1 = pd.read_parquet(ROOT / "research/deep_audit/r4_E2/out/shat_full.parquet").rename(columns={"delivery_utc": "t"})[["t", "s_final"]]
m = m.merge(B, on="t", how="left").merge(H1, on="t", how="left")
m["S"] = np.where(m.t < pd.Timestamp("2025-07-31", tz="UTC"), m.s_final, m.S)
m["S"] = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and np.isfinite(g.z.iloc[0]))
m = m[m.day.isin(ok[ok].index)].reset_index(drop=True)
print(f"days {m.day.nunique()}: {m.day.min()}..{m.day.max()}  (r3 from data/mirror/r3.csv; S = 0 after 2027-09-21)")

q0 = ev.book(m, 80, 40)
dd = pd.DataFrame({"day": m.day, "q0": q0, "y": m.y}).groupby("day").agg(qbar=("q0", "mean"), ybar=("y", "mean"))
dd.index = pd.to_datetime(dd.index)
dd["dm"] = 24 * dd.qbar * dd.ybar


def trailing(fn, lo, hi):
    """fn over days in [D-lo, D-hi] (calendar), realised to D-2."""
    out = {}
    for d in dd.index:
        w = dd[(dd.index >= d - pd.Timedelta(days=lo)) & (dd.index <= d - pd.Timedelta(days=hi))]
        out[d] = fn(w)
    return pd.Series(out)


def semi(w):
    x = w.ybar
    if len(x) < 30:
        return np.nan
    dv = x - x.mean()
    return np.sqrt(np.mean(np.minimum(dv, 0) ** 2)) / np.sqrt(np.mean(np.maximum(dv, 0) ** 2))


dd["rho"] = trailing(semi, 91, 2)
dd["sideL"] = trailing(lambda w: w.dm[w.qbar > 0].mean() if (w.qbar > 0).sum() >= 10 else np.nan, 61, 2)
dd["sideS"] = trailing(lambda w: w.dm[w.qbar < 0].mean() if (w.qbar < 0).sum() >= 10 else np.nan, 61, 2)
dd["p67"] = trailing(lambda w: w.qbar.abs().quantile(2 / 3) if len(w) >= 30 else np.nan, 121, 2)
qb, rho, p67 = dd.qbar, dd.rho, dd.p67
big = qb.abs() > p67
F = {
    "B1 SEMI_L": np.where((rho > 1.10) & (qb > 0), 0.5 * qb, qb),
    "B2 SEMI_LS": np.where(((rho > 1.10) & (qb > 0)) | ((rho < 1 / 1.10) & (qb < 0)), 0.5 * qb, qb),
    "B3 SIDE": np.where(((qb > 0) & (dd.sideL < 0)) | ((qb < 0) & (dd.sideS < 0)), 0.5 * qb, qb),
    "B4 CVX15": np.where(big, 1.5 * qb, qb),
    "B5 CCV05": np.where(big, 0.5 * qb, qb),
    "B6 LTAIL": np.where(big & (qb > 0), 0.5 * qb, qb),
    "B7 STAIL": np.where(big & (qb < 0), 0.5 * qb, qb),
}
DL = pd.DataFrame({k: qb - v for k, v in F.items()}, index=dd.index)
DL["qbar"] = qb
DL.index = DL.index.strftime("%Y-%m-%d"); DL.to_parquet(TMP / "delta.parquet")
for k in F:
    trig = DL[k].abs() > 1e-9
    print(f"  {k:12s} trigger share HIST {trig[DL.index < '2026-11-23'].mean():.2f}  r3 {trig[DL.index >= '2026-11-23'].mean():.2f}")
print(f"  rho>1.10 share HIST {np.mean(rho[dd.index < '2026-11-23'] > 1.1):.2f} r3 {np.mean(rho[dd.index >= '2026-11-23'] > 1.1):.2f}")

kz = pd.read_parquet(TMP / "kz_days.parquet").regime
PER = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("HIST arch+r1+r2", "2023-01-01", "2026-11-23"),
       ("r3 11-23..04-04", "2026-11-23", "2027-04-05"), ("r3 04-05..06-30", "2027-04-05", "2027-07-01"),
       ("OOS 07-01..09-21", "2027-07-01", "2027-09-22"), ("OOS 09-22..12-11 S=0", "2027-09-22", "9999"),
       ("OOS 07-01..12-11", "2027-07-01", "9999"), ("R3 all", "2026-11-23", "9999")]
dmap = pd.Series(m.day.to_numpy())
summary = {}
for K in (0.0195, 0.03):
    print(f"\n===== K {K}   (Δ EUR/day vs master target book; ex5 = drop 5 best days)")
    base = ev.day_pnl(m, q0, K)
    for p, a, b in PER:
        x = base[(base.index >= a) & (base.index < b)]
        print(f"  base {p:22s} {ev.fmt(ev.stat(x))}")
    for k in F:
        delta = m.day.map(DL[k]).fillna(0.0).to_numpy()
        q = np.clip(q0 - delta, -180, 180)
        d = ev.day_pnl(m, q, K) - base
        print(f"--- {k}")
        for p, a, b in PER:
            x = d[(d.index >= a) & (d.index < b)]
            s = ev.stat(x); summary[(K, k, p)] = s
            print(f"  {p:22s} n{len(x):4d} {ev.fmt(s)}")
        r3 = d[d.index >= "2025-01-01"]; rg = kz.reindex(r3.index)
        print("  by krejzac regime (2025+): " + " ".join(f"{g}:{r3[rg == g].mean():+.0f}(n{(rg == g).sum()})"
                                                      for g in ("one_sided_sell", "one_sided_buy", "mixed")))
pd.to_pickle(summary, TMP / "proxy_summary.pkl")
