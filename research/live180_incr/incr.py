"""Paired deltas vs the CURRENT live book (master e2fc631) for: (1) dropping the 10-13 UTC buy block, (3) leave-one-out
of the four recent live changes. Read-only; no API writes, nothing in bot/ touched.

Live book (proxy form of bot/strategy.py):
  day hours 06-23: q = clip(0.641*S + 2*shape14_h + 40*z*w(h), +-cap)   (0.641 = SIZE_BETA 0.025 / (2*K_REAL 0.0195))
  night 00-05    : q = clip(20*z, +-cap) when z is known, else 0
  then buys in 10-13 UTC dropped.
  shape14_h = mean over days D-15..D-2 (>=20 h each, >=7 days) of spread_h - day mean;  z = (mean_i f_i(D,00) - f_i(D-1,23)
  - 300)/2300 over the 4 wind providers;  w = 1 (h<12), 0.5 (12-17), 0 after.
Leave-one-out arms (one change reverted, rest live): beta 0.025->0.05 | buy block off | shape 0 | jump off (day 0, night 0;
night back to flat) | night jump off only | day jump 40->20 only.

Scoring, both pre-r3 (2025-07-31..2026-11-22, re-scored at cap 180) and r3 (2026-11-23..):
  proxy   : pnl_h = q*(y + k*q_us) - k*q^2, k = total self impact; q_us = our logged net (its own impact removed).
  re-clear: days with a released DA curve (data/orders_decode/curves etc.): remove q_us from the curve as a price-taking
            order, add q as a price-taking order, clear -> DA'; pnl_h = q*(DA + y - DA' + k*q_us - k*q), k = k_RT.
            Market orders, not the live limit ladder (the ladder's partial fills are not modelled).
Inputs (git-ignored): data/live180_incr/{r2_*,r3_*}.csv = VM rounds/{r2,r3}/analysis; S-hat from
research/deep_audit/r4_E2/out/shat_full.parquet (<2026-10-12) and runs/live/shat_final.jsonl (live, after).
  .venv/bin/python research/live180_incr/incr.py > research/live180_incr/out_incr.txt
"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402

KS = (0.0087, 0.02, 0.028)
CAP = 180.0
R3 = "2026-11-23"
BETA_Q = 0.025 / (2 * 0.0195)
CURVE_DIRS = [ROOT / "data/orders_decode/curves", ROOT / "data/sf_shadow/curves", ROOT / "data/sf_mayjun/curves",
              ROOT / "research/live_impact/cache"]


def load():
    fs = sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv"))) + sorted(glob.glob(str(ROOT / "data/live180_incr/r3_*.csv")))
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    df["t"] = pd.to_datetime(df.delivery_utc, utc=True)
    df = df.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    df["day"], df["h"] = df.t.dt.strftime("%Y-%m-%d"), df.t.dt.hour
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    df["wmean"] = W.mean(1)
    df["y"], df["da"] = df["market.spread_eur_mwh"], df["market.day_ahead_price_eur_mwh"]
    df["q_us"] = df["team.net_energy_mwh"].fillna(0.0)
    H = pd.read_parquet(ROOT / "research/deep_audit/r4_E2/out/shat_full.parquet").rename(columns={"delivery_utc": "t"})
    rows = [json.loads(l) for l in open(ROOT / "runs/live/shat_final.jsonl")]
    L = pd.DataFrame([(pd.Timestamp(p).tz_convert("UTC"), s) for r in rows for p, s in zip(r["products"], r["s_hat"])],
                     columns=["t", "s_live"]).drop_duplicates("t", keep="last")
    m = df.merge(H[["t", "s_final"]], on="t", how="left").merge(L, on="t", how="left")
    m["S"] = np.where(m.t < pd.Timestamp("2026-10-12", tz="UTC"), m.s_final, m.s_live)
    # z per day from the provider-mean wind forecasts (D 00:00 minus D-1 23:00)
    key = m.set_index(["day", "h"]).wmean
    z = {}
    for d in m.day.unique():
        prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
        a, b = key.get((d, 0)), key.get((prev, 23))
        z[d] = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
    m["z"] = m.day.map(z)
    # 14-day hour shape ending D-2
    P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first")
    P.index = pd.to_datetime(P.index)
    R = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
    SH = {}
    for d0 in pd.to_datetime(m.day.unique()):
        w = R[(R.index >= d0 - pd.Timedelta(days=15)) & (R.index < d0 - pd.Timedelta(days=1))]
        SH[d0] = w.mean() if len(w) >= 7 else None
    m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
                  else 0.0 for d, h in zip(m.day, m.h)]
    # complete days only: 24 settled hours with S on all 18 day hours
    ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and g[g.h >= 6].S.notna().sum() == 18)
    m = m[m.day.isin(ok[ok].index) & (m.day >= "2025-07-31")].reset_index(drop=True)
    m["per"] = np.where(m.day >= R3, "r3", "pre")
    return m


def book(m, beta_q=BETA_Q, nobuy=True, shape_mw=2.0, jump_day=40.0, jump_night=20.0):
    h = m.h.to_numpy()
    z = m.z.to_numpy()
    zk = np.isfinite(z)
    w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
    q = beta_q * m.S.fillna(0).to_numpy() + shape_mw * m["shape"].to_numpy() + jump_day * np.where(zk, z, 0) * w
    night = h < 6
    q = np.where(night, np.where(zk & (jump_night > 0), jump_night * np.where(zk, z, 0), 0.0), q)
    q = np.clip(q, -CAP, CAP)
    if nobuy:
        q = np.where((h >= 10) & (h <= 13) & (q > 0), 0.0, q)
    return q


def proxy_day(m, q, k):
    return pd.Series(q * (m.y + k * m.q_us) - k * q * q).groupby(m.day).sum()


def _curves(ds):
    for d in CURVE_DIRS:
        p = d / f"curves_{ds}.json"
        if p.exists():
            j = json.loads(p.read_text())
            if j.get("products"):
                return {pd.Timestamp(c["delivery_start"]).tz_convert("UTC"):
                        tuple(np.asarray(c[x], float) for x in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
                        for c in j["products"]}
    return None


def reclear_das(m, books):
    """{book: array DA' per row (nan where no curve)}; plus the sanity DA of the unchanged curve."""
    out = {b: np.full(len(m), np.nan) for b in books}
    base = np.full(len(m), np.nan)
    for ds, g in m.groupby("day"):
        cv = _curves(ds)
        if cv is None:
            continue
        for i, t, qu in zip(g.index, g.t, g.q_us):
            if t not in cv:
                continue
            p, s, d = cv[t]
            base[i] = clear(p, s, d)[0]
            s0, d0 = (s, d - qu) if qu > 0 else (s + qu, d)  # remove our filled net as a price taker
            for b, q in books.items():
                qq = q[i]
                out[b][i] = clear(p, s0, d0 + qq)[0] if qq > 0 else clear(p, s0 - qq, d0)[0]
    return out, base


def rc_day(m, q, da2, k, full_days):
    v = q * (m.da + m.y - da2 + k * m.q_us) - k * q * q
    v = np.where(q == 0, 0.0, v)
    s = pd.Series(v).groupby(m.day).sum()
    return s[s.index.isin(full_days)]


def tstat(x):
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def stat(dd):
    ex5 = dd.drop(dd.nlargest(5).index).mean() if len(dd) > 6 else np.nan
    mo = dd.groupby(pd.to_datetime(dd.index).to_period("M")).mean()
    return dict(n=len(dd), mean=dd.mean(), t=tstat(dd), ex5=ex5, mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()))


def fmt(s):
    return f"{s['mean']:+7.0f} t{s['t']:+5.2f} ex5 {s['ex5']:+6.0f} m+{s['mpos']}/-{s['mneg']} n{s['n']}"


def main():
    m = load()
    dper = m.groupby("day").per.first()
    print(f"days: pre {int((dper == 'pre').sum())} ({dper[dper == 'pre'].index.min()}..{dper[dper == 'pre'].index.max()}), "
          f"r3 {int((dper == 'r3').sum())} ({dper[dper == 'r3'].index.min()}..{dper[dper == 'r3'].index.max()})")
    live = dict()
    arms = {
        "LIVE": dict(),
        "Q1 no buy block": dict(nobuy=False),
        "LOO beta 0.05": dict(beta_q=0.05 / 0.039),
        "LOO buy block": dict(nobuy=False),
        "LOO shape": dict(shape_mw=0.0),
        "LOO jump (day+night)": dict(jump_day=0.0, jump_night=0.0),
        "LOO night jump only": dict(jump_night=0.0),
        "LOO day jump 40->20": dict(jump_day=20.0),
        "ALL four off": dict(beta_q=0.05 / 0.039, nobuy=False, shape_mw=0.0, jump_day=0.0, jump_night=0.0),
    }
    Q = {a: book(m, **{**live, **kw}) for a, kw in arms.items()}
    das, base = reclear_das(m, Q)
    ok = np.isfinite(base)
    full_days = set(pd.Series(ok).groupby(m.day).all().pipe(lambda s: s[s].index))
    print(f"re-clear days (curve for all 24 h): pre {sum(dper[d] == 'pre' for d in full_days)}, "
          f"r3 {sum(dper[d] == 'r3' for d in full_days)} ({max((d for d in full_days if dper[d] == 'r3'), default='-')} last)")
    print(f"re-clear sanity: hours with curve {ok.sum()}, |DA(curve)-DA(actual)| median {np.nanmedian(np.abs(base - m.da)):.2f}, "
          f"p90 {np.nanpercentile(np.abs(base - m.da), 90):.2f}")
    print(f"live |q| mean day hours: pre {np.abs(Q['LIVE'][(m.per == 'pre') & (m.h >= 6)]).mean():.1f}, "
          f"r3 {np.abs(Q['LIVE'][(m.per == 'r3') & (m.h >= 6)]).mean():.1f}; share at cap {np.mean(np.abs(Q['LIVE']) >= CAP):.4f}")
    print("\nDelta = LIVE minus arm (positive => the live change/block ADDS money).  Q1 row: arm minus LIVE (positive => remove block).")
    rows = []
    for a in arms:
        if a == "LIVE":
            continue
        sign = -1 if a.startswith("Q1") else 1
        for src in ("proxy", "reclear"):
            for k in KS:
                if src == "proxy":
                    x, y = proxy_day(m, Q["LIVE"], k), proxy_day(m, Q[a], k)
                else:
                    x, y = rc_day(m, Q["LIVE"], das["LIVE"], k, full_days), rc_day(m, Q[a], das[a], k, full_days)
                dd = (sign * (x - y)).dropna()
                r = {"arm": a, "src": src, "k": k}
                for p in ("pre", "r3"):
                    s = stat(dd[dd.index.map(dper) == p])
                    r.update({f"{p}_{kk}": v for kk, v in s.items()})
                r["zB"] = (r["pre_t"] + r["r3_t"]) / np.sqrt(2) if np.isfinite(r["pre_t"]) and np.isfinite(r["r3_t"]) else np.nan
                rows.append(r)
                pre = stat(dd[dd.index.map(dper) == "pre"]); r3 = stat(dd[dd.index.map(dper) == "r3"])
                print(f"{a:22s} {src:7s} k{k:<6} pre {fmt(pre)} | r3 {fmt(r3)} | zB {r['zB']:+.2f}")
        print()
    pd.DataFrame(rows).to_csv(Path(__file__).with_name("out_incr.csv"), index=False)
    # r3 halves and the shape-on interaction for the buy block (proxy, k 0.02)
    print("buy block (LIVE - no block), proxy k0.02, by r3 half and with/without the shape tilt:")
    for nm, kw in (("shape on (live)", {}), ("shape off", dict(shape_mw=0.0))):
        a, b = book(m, **kw), book(m, nobuy=False, **kw)
        dd = proxy_day(m, a, 0.02) - proxy_day(m, b, 0.02)
        r3 = dd[dd.index.map(dper) == "r3"]
        h1, h2 = r3.iloc[: len(r3) // 2], r3.iloc[len(r3) // 2:]
        print(f"  {nm:16s} pre {fmt(stat(dd[dd.index.map(dper) == 'pre']))} | r3 {fmt(stat(r3))} | "
              f"r3 h1 {h1.mean():+.0f} (t{tstat(h1):+.2f}) h2 {h2.mean():+.0f} (t{tstat(h2):+.2f})")


if __name__ == "__main__":
    main()
