"""Does more size on high-|S_hat| hours, or day-level conviction concentration, pay at 180 MW after impact?

Linear proxy per hour: y_ex = y + K*q_logged (strip our own logged impact), pnl(q) = q*(y_ex - K*q).
Field is held fixed (its -3.6 EUR/MWh per 100 MW is already in y). K = 0.0195 own; stress K = 0.036
(field per-MW impact, i.e. if our extra size were priced like the crowd's).
Book rules common to all variants: hours 00-05 off, live buy-off 10-13 UTC (r3 only, it is live), cap per era.
Eras: hist 2023-07..2024-12 (archive, no rivals, own K only, S = recomputed v2), r1 20 MW, r2 60 MW, r3 180 MW
(live logged S_hat). Paired daily deltas vs live beta 0.025 (and vs 0.05).
Optimal linear beta = slope of y_ex on S_hat (q* = E[y|S]/(2K) = b*S/(2K)), reported by era and month.
Run: .venv/bin/python -I research/lead180_size/sizing.py   (after leaders.py)
"""
import json
import sys

import numpy as np
import pandas as pd

ROOT = "/home/dev/projects/personal/second-foundation-quant"
OUT = f"{ROOT}/data/lead180_size"
K0 = 0.0195
TWO_K = 2 * 0.0195  # bot's sizing denominator


def logged_q():
    q = {}
    for line in open(f"{ROOT}/runs/live/pnl.jsonl"):
        r = json.loads(line)
        for h in r["hours"]:
            k = (r["day"], int(h["hour"]))
            q[k] = q.get(k, 0.0) + (1 if h["side"] == "buy" else -1) * (h["filled"] or 0.0)
    return q


def live_hours():
    H = pd.read_parquet(f"{OUT}/hours.parquet")
    q = logged_q()
    H["q_us"] = [q.get((d, h), 0.0) for d, h in zip(H.day, H.hour)]
    H["has_log"] = H.day.isin({d for d, _ in q})
    H["era"] = H.cap.map({20.0: "r1_20", 60.0: "r2_60", 180.0: "r3_180"})
    return H[H.s.notna() & H.y.notna()].copy()


def hist_hours():
    d = pd.read_parquet(f"{ROOT}/data/dayside2_size/hist.parquet")
    rows = []
    for r in d.itertuples():
        for h in range(24):
            rows.append(dict(day=r.day, hour=h, s=float(r.S[h]), y=float(r.spread[h])))
    H = pd.DataFrame(rows)
    H["q_us"] = 0.0; H["has_log"] = True; H["cap"] = 60.0; H["era"] = "hist"
    return H


def books(H, cap, buyoff):
    s = H.s.values
    tr = (H.hour.values >= 6)
    nb = ~((H.hour.values >= 10) & (H.hour.values <= 13) & (s > 0)) if buyoff else np.ones(len(H), bool)
    m = tr & nb
    lin = lambda b: np.clip(b * s / TWO_K, -cap, cap) * m
    out = {f"b{b:g}": lin(b) for b in [0, 0.0125, 0.025, 0.05, 0.1, 0.2, 0.4, 1.0]}
    ref = np.abs(out["b0.05"]).sum()  # gross-matched variants: same total MWh as beta 0.05 within the era

    def match(q):
        g = np.abs(q).sum()
        q = q * (ref / g if g > 0 else 0)
        return np.clip(q, -cap, cap)
    out["sign gm"] = match(np.sign(s) * m)
    for c in (10, 15, 20, 30):  # fixed flat size, no era-wide normalisation (gate-legal as written)
        out[f"flat{c}"] = np.clip(c * np.sign(s), -cap, cap) * m
    out["flat20 |S|<25"] = out["flat20"] * (a_ := np.abs(s) < 25)
    out["|S|^2 gm"] = match(np.sign(s) * s * s * m)
    a = np.abs(s)
    rk = H.assign(a=a * m).groupby("day").a.rank(ascending=False).values
    out["top4h gm"] = match(np.sign(s) * a * m * (rk <= 4))
    out["top8h gm"] = match(np.sign(s) * a * m * (rk <= 8))
    out["thr|S|>15 b0.05"] = out["b0.05"] * (a > 15)
    # day conviction: |mean S (06-23)| relative to walk-forward median of prior days (lag 1 day is fine: S is gate-known)
    dm = H[H.hour >= 6].groupby("day").s.mean()
    med = dm.abs().expanding().median().shift(1).fillna(dm.abs().iloc[:5].median())
    mult = (dm.abs() / med).clip(0, 3)
    mm = H.day.map(mult).fillna(1.0).values
    out["dayconv b0.05"] = np.clip(out["b0.05"] * mm, -cap, cap)
    agree = np.sign(s) == np.sign(H.day.map(dm).values)
    out["dayagree2x b0.05"] = np.clip(out["b0.05"] * np.where(agree, 2.0, 0.0), -cap, cap)
    out["day-dir only b0.05"] = np.clip(0.05 * H.day.map(dm).values / TWO_K, -cap, cap) * m
    return out


def evaluate(H, era, cap, buyoff, K):
    y_ex = H.y.values + K0 * H.q_us.values
    B = books(H, cap, buyoff)
    day = H.day.values
    daily = {k: pd.Series(q * (y_ex - K * q)).groupby(day).sum() for k, q in B.items()}
    gross = {k: np.abs(q).sum() / H.day.nunique() / 18 for k, q in B.items()}
    base = daily["b0.025"]
    rows = []
    for k, v in daily.items():
        dv = v - base
        dv5 = v - daily["b0.05"]
        t = dv.mean() / dv.std() * np.sqrt(len(dv)) if dv.std() > 0 else 0.0
        t5 = dv5.mean() / dv5.std() * np.sqrt(len(dv5)) if dv5.std() > 0 else 0.0
        ex5 = dv.sum() - dv.sort_values(ascending=False).head(5).sum()
        mon = dv.groupby(dv.index.str[:7]).mean()
        half = len(dv) // 2
        th = [dv.iloc[i].mean() / dv.iloc[i].std() * np.sqrt(len(dv.iloc[i])) if dv.iloc[i].std() > 0 else 0.0
              for i in (slice(0, half), slice(half, None))]
        rows.append(dict(era=era, K=K, variant=k, mean=v.mean(), d_vs025=dv.mean(), t_vs025=t, ex5_k=ex5 / 1e3,
                         d_vs05=dv5.mean(), t_vs05=t5, mw=gross[k], months_pos=f"{(mon > 0).sum()}/{len(mon)}", t_h1=th[0], t_h2=th[1]))
    return pd.DataFrame(rows), daily


def slopes(H, era):
    y_ex = H.y + K0 * H.q_us
    m = H.hour >= 6
    x, y = H.s[m], y_ex[m]
    b = np.polyfit(x, y, 1)[0]
    # day-clustered se for the slope
    e = y - (np.polyfit(x, y, 1)[0] * x + np.polyfit(x, y, 1)[1])
    xc = x - x.mean()
    g = pd.DataFrame(dict(d=H.day[m], u=xc * e)).groupby("d").u.sum()
    se = np.sqrt((g ** 2).sum()) / (xc ** 2).sum()
    # day-mean and within-day slopes
    D = pd.DataFrame(dict(d=H.day[m], s=x, y=y))
    dmn = D.groupby("d")[["s", "y"]].transform("mean")
    bd = np.polyfit(D.groupby("d").s.mean(), D.groupby("d").y.mean(), 1)[0]
    bw = np.polyfit(D.s - dmn.s, D.y - dmn.y, 1)[0]
    return dict(era=era, n_days=H.day.nunique(), slope=b, t=b / se, corr=np.corrcoef(x, y)[0, 1],
                slope_daymean=bd, slope_within=bw, sd_S=x.std(), mean_absS=x.abs().mean())


def main():
    L = live_hours()
    Hh = hist_hours()
    eras = [("hist", Hh, 60.0, False), ("hist@180", Hh, 180.0, False)]
    for e, cap in [("r1_20", 20.0), ("r2_60", 60.0), ("r3_180", 180.0)]:
        eras.append((e, L[(L.era == e) & L.has_log], cap, e == "r3_180"))
    eras.append(("r2@180", L[(L.era == "r2_60") & L.has_log], 180.0, False))

    print("=== optimal linear beta = slope of y_ex on S_hat (hours 06-23), day-clustered t ===")
    S = [slopes(H, e) for e, H, _, _ in eras if not e.endswith("@180")]
    r3 = L[(L.era == "r3_180") & L.has_log]
    for mth, g in r3.groupby(r3.day.str[:7]):
        S.append(slopes(g, f"r3 {mth}"))
    r2 = L[(L.era == "r2_60") & L.has_log]
    for half, g in [("r2 H1", r2[r2.day < "2026-03-25"]), ("r2 H2", r2[r2.day >= "2026-03-25"])]:
        S.append(slopes(g, half))
    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(pd.DataFrame(S).to_string(index=False))

    allr = []
    for K in [K0, 0.036]:
        for e, H, cap, bo in eras:
            R, daily = evaluate(H, e, cap, bo, K)
            allr.append(R)
            if e == "r3_180" and K == K0:
                pd.DataFrame(daily).to_parquet(f"{OUT}/r3_daily_proxy.parquet")
                dm = pd.DataFrame(daily)
                print("\n=== r3 by month, mean EUR/d (K 0.0195) ===")
                print((dm.groupby(dm.index.str[:7]).mean() / 1e3).round(2).T.to_string())
    R = pd.concat(allr)
    R.to_csv(f"{OUT}/sizing_results.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_rows", 500, "display.float_format", "{:.2f}".format):
        for (e, K), g in R.groupby(["era", "K"], sort=False):
            print(f"\n=== {e}  K {K} ===")
            print(g.drop(columns=["era", "K"]).to_string(index=False))

    # proxy validity on r3: logged q*y vs actual logged pnl
    a = r3.assign(p=r3.q_us * r3.y).groupby("day").p.sum()
    print(f"\nproxy check r3: sum q_us*y per day mean {a.mean():.0f} EUR/d over {len(a)} days; mean |q_us| (06-23) {r3[r3.hour >= 6].q_us.abs().mean():.1f} MW")


if __name__ == "__main__":
    sys.exit(main())
