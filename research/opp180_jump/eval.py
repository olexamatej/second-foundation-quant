"""Wind-jump overlay size scan (day c MW/z, night c/2) on the 2023-24 archive, r1, r2 and r3 (to 2027-06-28).

Book (proxy of bot/strategy.py on master, BUY_OFF removed):
  day 06-23: q = clip(0.641*S + 2*shape14_h + c*z*w(h), +-180)   w = 1 (h<12), 0.5 (12-17), 0 after
  night 00-05: q = clip(n*z, +-180)                               (night book = jump alone)
  z = (mean_i f_i(D,00) - f_i(D-1,23) - 300) / 2300 over the 4 wind providers (gate-known: both forecasts are in the
  D-1 and D-2 briefs); shape14 = mean over D-15..D-2 of (spread_h - day mean) (spreads to D-2 only).
S (pre-tilt S_hat): r1/r2 research/deep_audit/r4_E2/out/shat_full.parquet (<2026-10-12), then runs/live/shat_final.jsonl
(post-tilt for 2027-03-08..04-04: shape and jump20 tilt subtracted, factor 2*0.0195/0.025). No S on the archive and on
r3 after 2027-04-04: there S = 0 (shape-only base), which only changes the impact cross term.
Score: pnl_h = q*(y_clean - K*q), y_clean = y + K*q_us (our own logged impact removed; archive q_us = 0).
  .venv/bin/python -I research/opp180_jump/eval.py > research/opp180_jump/out_eval.txt
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CAP, BQ, FAC = 180.0, 0.025 / (2 * 0.0195), 2 * 0.0195 / 0.025
SIZES = [(0, 0), (20, 10), (40, 20), (60, 30), (80, 40), (120, 60)]
EXTRA = [(80, 0), (80, 20), (80, 60), (40, 40), (60, 40), (120, 40)]
LIVE = (80, 40)
PERIODS = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"),
           ("r1", "2025-01-01", "2025-07-31"), ("r2", "2025-07-31", "2026-11-23"),
           ("r3<=03-31", "2026-11-23", "2027-04-01"), ("r3 04-06", "2027-04-01", "2027-06-29"),
           ("HIST", "2023-01-01", "2026-11-23"), ("R3", "2026-11-23", "2027-06-29")]


def load_archive():
    fs = sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))
    a = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    out = pd.DataFrame({"t": pd.to_datetime(a.delivery_utc, utc=True), "y": a.spread_eur_mwh,
                        "wmean": a[[f"wind_forecaster_{i}" for i in range(1, 5)]].mean(1), "q_us": 0.0})
    return out


def load_vm():
    fs = sorted(glob.glob(str(ROOT / "data/opp180_jump/r*.csv")))
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True), "y": df["market.spread_eur_mwh"],
                         "wmean": W.mean(1), "q_us": df["team.net_energy_mwh"].fillna(0.0)})


def load():
    m = pd.concat([load_archive(), load_vm()], ignore_index=True)
    m = m.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
    key = m.set_index(["day", "h"]).wmean
    z = {}
    for d in m.day.unique():
        prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
        a, b = key.get((d, 0)), key.get((prev, 23))
        z[d] = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
    m["z"] = m.day.map(z)
    P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first")
    P.index = pd.to_datetime(P.index)
    R = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
    SH = {}
    for d0 in pd.to_datetime(m.day.unique()):
        w = R[(R.index >= d0 - pd.Timedelta(days=15)) & (R.index < d0 - pd.Timedelta(days=1))]
        SH[d0] = w.mean() if len(w) >= 7 else None
    m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
                  else 0.0 for d, h in zip(m.day, m.h)]
    # S_hat, pre-tilt
    H = pd.read_parquet(ROOT / "research/deep_audit/r4_E2/out/shat_full.parquet").rename(columns={"delivery_utc": "t"})
    rows = []
    for l in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(l)
        sh = 2.0 if "shape14x2" in r["strategy"] else 0.0
        jp = 20.0 if "-jump20" in r["strategy"] else 0.0
        for p, s in zip(r["products"], r["s_hat"]):
            rows.append((pd.Timestamp(p).tz_convert("UTC"), s, sh, jp))
    L = pd.DataFrame(rows, columns=["t", "s_live", "tsh", "tjp"]).drop_duplicates("t", keep="last")
    m = m.merge(H[["t", "s_final"]], on="t", how="left").merge(L, on="t", how="left")
    wv = np.where(m.h < 12, 1.0, np.where(m.h < 18, 0.5, 0.0))
    s_live = m.s_live - (m.tsh.fillna(0) * m["shape"] + m.tjp.fillna(0) * m.z.fillna(0) * wv) * FAC
    m["S"] = np.where(m.t < pd.Timestamp("2026-10-12", tz="UTC"), m.s_final, s_live)
    m["S"] = np.where(m.h < 6, 0.0, m.S)
    m["hasS"] = m.groupby("day").S.transform(lambda s: s.notna().all())
    m["S"] = m.S.fillna(0.0)
    ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and np.isfinite(g.z.iloc[0]))
    m = m[m.day.isin(ok[ok].index)].reset_index(drop=True)
    return m


def book(m, c, n):
    h, z = m.h.to_numpy(), m.z.to_numpy()
    w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
    q = BQ * m.S.to_numpy() + 2.0 * m["shape"].to_numpy() + c * z * w
    q = np.where(h < 6, n * z, q)
    return np.clip(q, -CAP, CAP)


def day_pnl(m, q, k):
    yc = m.y + k * m.q_us
    return pd.Series((q * (yc - k * q)).to_numpy()).groupby(m.day.to_numpy()).sum()


def tstat(x):
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def stat(dd):
    mo = dd.groupby(pd.to_datetime(dd.index).to_period("M")).mean()
    return dict(n=len(dd), mean=dd.mean(), t=tstat(dd), worst=dd.min(), q05=dd.quantile(0.05),
                ex5=dd.drop(dd.nlargest(5).index).mean(), mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()))


def cstar(m, k, sel):
    """Closed-form optimum of the overlay (clip ignored): c* = (E[x y_c] - 2k E[q0 x]) / (2k E[x^2]), x = z*w per MW/z,
    night uses n* the same way with q0 = 0. Bootstrap by day (500 draws) for the 10/50/90 % quantiles."""
    h, z = m.h.to_numpy(), m.z.to_numpy()
    w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
    yc = (m.y + k * m.q_us).to_numpy()
    q0 = BQ * m.S.to_numpy() + 2.0 * m["shape"].to_numpy()
    out = {}
    for nm, hm, x, base in (("day", h >= 6, z * w, q0), ("night", h < 6, z, 0 * q0)):
        msk = sel & hm
        g = pd.DataFrame({"d": m.day[msk].to_numpy(), "a": (x * yc - 2 * k * base * x)[msk], "b": (2 * k * x * x)[msk]})
        D = g.groupby("d")[["a", "b"]].sum()
        rng = np.random.default_rng(0)
        bs = [D.iloc[i].a.sum() / D.iloc[i].b.sum() for i in (rng.integers(0, len(D), len(D)) for _ in range(500))]
        out[nm] = (D.a.sum() / D.b.sum(), *np.percentile(bs, [10, 50, 90]))
    return out


def fmt(s):
    return (f"{s['mean']:+7.0f} t{s['t']:+5.2f} worst {s['worst']:+7.0f} q05 {s['q05']:+6.0f} ex5 {s['ex5']:+6.0f} "
            f"m+{s['mpos']}/-{s['mneg']}")


def main():
    m = load()
    dd = m.groupby("day").first()
    print(f"days used {len(dd)}: {dd.index.min()}..{dd.index.max()}; days with S_hat {int(dd.hasS.sum())}")
    for p, a, b in PERIODS:
        s = dd[(dd.index >= a) & (dd.index < b)]
        print(f"  {p:10s} n {len(s):4d}  {s.index.min()}..{s.index.max()}  with S {int(s.hasS.sum())}  z sd {s.z.std():.2f}")
    rows = []
    for k in (0.0195, 0.03):
        P = {(c, n): day_pnl(m, book(m, c, n), k) for c, n in SIZES + EXTRA}
        base0, live = P[(0, 0)], P[LIVE]
        print(f"\n===== K = {k}   overlay = arm minus no-jump book (EUR/day); 'vs live' = arm minus {LIVE[0]}/{LIVE[1]}")
        for p, a, b in PERIODS:
            sel = (base0.index >= a) & (base0.index < b)
            print(f"-- {p} (n {sel.sum()})")
            for cn in SIZES + EXTRA:
                if cn == (0, 0):
                    continue
                s = stat((P[cn] - base0)[sel]); v = stat((P[cn] - live)[sel])
                print(f"  {cn[0]:3d}/{cn[1]:<3d} overlay {fmt(s)} | vs live {v['mean']:+6.0f} t{v['t']:+5.2f}")
                rows.append(dict(k=k, period=p, day_mw=cn[0], night_mw=cn[1], **{f"ov_{x}": y for x, y in s.items()},
                                 **{f"vl_{x}": y for x, y in v.items()}))
        print(f"-- closed-form optimum c* (MW/z, clip ignored), point [bootstrap p10 p50 p90]")
        for p, a, b in PERIODS:
            sel = ((m.day >= a) & (m.day < b)).to_numpy()
            o = cstar(m, k, sel)
            print(f"  {p:10s} day {o['day'][0]:6.0f} [{o['day'][1]:5.0f} {o['day'][2]:5.0f} {o['day'][3]:5.0f}]   "
                  f"night {o['night'][0]:6.0f} [{o['night'][1]:5.0f} {o['night'][2]:5.0f} {o['night'][3]:5.0f}]")
    pd.DataFrame(rows).to_csv(Path(__file__).with_name("out_eval.csv"), index=False)


if __name__ == "__main__":
    main()
