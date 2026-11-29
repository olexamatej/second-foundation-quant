"""s_fc_blend: trailing-accuracy forecaster blend vs fixed da_weights, as an implied-spread leg. See PREREG.md.
Usage: python fcb.py legs | reclear | proxy"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
OUT = Path(__file__).parent
TECH = ["wind", "load", "solar"]
NAMES = ["B14h", "BEST7h", "B28"]
KS = {"wind": -0.0191, "solar": -0.0195, "load": 0.0211}


def load(p):
    d = pd.read_csv(p)
    t = pd.to_datetime(d.delivery_utc, utc=True)
    o = pd.DataFrame({"t": t, "day": t.dt.strftime("%Y-%m-%d"), "h": t.dt.hour, "m": t.dt.month})
    o["da"] = d["market.day_ahead_price_eur_mwh"]; o["s"] = d["market.spread_eur_mwh"]
    o["n"] = d.get("team.net_energy_mwh", np.nan)
    for x in TECH:
        F = np.array([json.loads(v) if isinstance(v, str) else [np.nan] * 4 for v in d[f"forecasts.{x}.forecasters_mw"]], float)
        for i in range(4): o[f"{x}_f{i}"] = F[:, i]
        o[f"{x}_dav"] = d[f"forecasts.{x}.da_view_mw"]; o[f"{x}_r"] = d[f"forecasts.{x}.realised_mw"]
        o[f"{x}_k"] = KS[x]  # constant in the sim (r3live: std 0)
    return o


def blend(d, x, N, by_hour, best):
    """Gate-legal blend for tech x: MAE over delivery days D-N-1..D-2 (calendar), per hour or pooled."""
    days = pd.date_range(d.day.min(), d.day.max()).strftime("%Y-%m-%d")
    ae = []
    for i in range(4):
        p = d.pivot_table(index="day", columns="h", values=None, aggfunc="first") if False else None
        e = (d[f"{x}_f{i}"] - d[f"{x}_r"]).abs()
        piv = pd.DataFrame({"day": d.day, "h": d.h, "e": e}).pivot_table(index="day", columns="h", values="e").reindex(days)
        if by_hour:
            m = piv.rolling(N, min_periods=N // 2).mean().shift(2)
        else:
            dm = piv.mean(axis=1).rolling(N, min_periods=N // 2).mean().shift(2)
            m = pd.DataFrame({h: dm for h in piv.columns})
        ae.append(m)
    A = np.stack([a.values for a in ae], -1)  # day x hour x 4
    if best:
        W = np.zeros_like(A); idx = np.nanargmin(np.where(np.isnan(A), np.inf, A), -1)
        np.put_along_axis(W, idx[..., None], 1.0, -1); W[np.isnan(A).any(-1)] = np.nan
    else:
        W = 1 / np.maximum(A, 1.0); W = W / W.sum(-1, keepdims=True)
    di = {k: j for j, k in enumerate(days)}; hi = {h: j for j, h in enumerate(ae[0].columns)}
    r = np.array([di[a] for a in d.day]); c = np.array([hi[h] for h in d.h])
    w = W[r, c]  # rows x 4
    Fm = d[[f"{x}_f{i}" for i in range(4)]].values
    b = np.nansum(w * Fm, 1); b[np.isnan(w).any(1) | np.isnan(Fm).any(1)] = np.nan
    return b


def legs(d):
    out = {}
    cfg = {"B14h": (14, True, False, TECH), "BEST7h": (7, True, True, TECH), "B28": (28, False, False, ["wind", "load"])}
    summer = d.m.between(4, 9).values
    for n, (N, byh, best, techs) in cfg.items():
        G = np.zeros(len(d))
        for x in techs:
            g = (blend(d, x, N, byh, best) - d[f"{x}_dav"].values) * d[f"{x}_k"].values
            g = np.nan_to_num(g)
            if x == "solar": g = np.where(summer, g, 0.0)
            G += g
            d[f"{n}_g_{x}"] = g
        d[n] = np.clip(4 * G, -60, 60)
    return d


def frame():
    SRC = ["r2a", "r2b", "r3_2026-11-23", "r3_2027-04-01", "r3_2028"]  # sf.krejzac.cz mirror GETs, cached in /tmp/sfk/fcb_dl
    d = pd.concat([load(f"/tmp/sfk/fcb_dl/{f}.csv") for f in SRC] + [load("/tmp/sfk/cmp/r3live.csv")], ignore_index=True)
    d = d.sort_values("t").drop_duplicates("t").reset_index(drop=True)
    d = legs(d); d["rt"] = d.da + d.s
    return d


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "legs":
        d = frame(); d.to_parquet("/tmp/sfk/fcb_legs.parquet")
        # diagnostic: does the gap predict the spread? (all hours, by era)
        for lab, a, b in [("R2", "2025-07-31", "2026-11-23"), ("S26", "2026-05-06", "2026-10-01"), ("S27", "2027-04-01", "2027-10-01"),
                          ("R3w", "2027-10-01", "2028-02-15"), ("2028", "2028-04-20", "2028-05-29")]:
            m = (d.day >= a) & (d.day < b)
            print(lab, int(m.sum()), " ".join(f"{n}: corr {np.corrcoef(d.loc[m, n], d.loc[m, 's'])[0,1]:+.3f} |q| {d.loc[m, n].abs().mean():.1f}" for n in NAMES))
            for x in TECH:
                print("   ", x, " ".join(f"{n} {np.corrcoef(d.loc[m, f'{n}_g_{x}'], d.loc[m, 's'])[0,1]:+.3f}" for n in NAMES if f"{n}_g_{x}" in d and d.loc[m, f'{n}_g_{x}'].std() > 0))
    elif what == "reclear":
        import importlib.util
        spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
        rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
        d = pd.read_parquet("/tmp/sfk/fcb_legs.parquet"); F = d.set_index("t")
        books, nets = rc.own_books(); cf = rc.curves()
        mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
        rows = []
        for day, f in sorted(cf.items()):
            if day not in books or day < "2026-05-06": continue
            cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
            for pr in json.loads(Path(f).read_text())["products"]:
                t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
                if t not in F.index: continue
                r = F.loc[t]
                if not np.isfinite(r.rt): continue
                pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
                live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
                Sb, Db = rc.strip(pp, S, D, live)
                rec = dict(day=day, h=t.hour, rt=r.rt, q_own=q_own, sc=sc, cap=cap)
                q, cp = rc.reclear(pp, Sb, Db, live); rec["OWN|q"], rec["OWN|cp"] = q, cp
                for k in NAMES:
                    leg = float(np.clip(q_own + sc * r[k], -cap, cap) - q_own); rec[k + "|leg"] = leg
                    rec[k + "|q"], rec[k + "|cp"] = (q, cp) if abs(leg) < 0.1 else rc.reclear(pp, Sb, Db, live + mkt(leg))
                rows.append(rec)
        R = pd.DataFrame(rows); R.to_parquet("/tmp/sfk/fcb_reclear.parquet")
        print("rows", len(R), R.day.min(), R.day.max(), "selfcheck", (abs(R["OWN|q"] - R.q_own) < 0.5).mean().round(4))
