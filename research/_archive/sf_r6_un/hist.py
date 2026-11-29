"""History 550 d sign check (leaders60/crowd180 gate engine: recorded walk-forward Ŝ, DA-curve re-clear, realised − K·net)
of H13 ×s on days U > walk-forward q80, hours 06-23 UTC (night off, as live). Plus calibration of U vs |spread − Ŝ|.
Run: .venv/bin/python -I research/sf_r6_un/hist.py > research/sf_r6_un/out_hist.txt"""
import sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing")); sys.path.insert(0, str(HERE))
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from live import wf_flag, tstat  # noqa: E402
KS = (0.0087, 0.02, 0.028)
G = {}


def init(rec, px, curves, flags):
    G.update(rec=rec, px=px, curves=curves, flags=flags); rs.WEAK_S = 13.0


def settle(job):
    uc, sc, k = job
    rec, px, curves = G["rec"], G["px"], G["curves"]
    fl = G["flags"].get(uc)
    out = []
    for day, g in rec.groupby("day", sort=True):
        f = sc if (fl is not None and bool(fl.get(pd.Timestamp(day, tz="UTC"), False))) else 1.0
        pnl = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            if t.hour < 6:
                continue
            cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            ob = [(s, p, v * f) for s, p, v in rs.ladder(r.s_hat, r.d_hat + r.shift, 60.0, 10, -500.0, 4000.0)]
            if not ob:
                continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(x if sd == "buy" else -x for (sd, _, _), x in zip(ob, fills))
            pnl += net * (pr["realised"] - k * net - (pr["da"] + (p - base)))
        out.append((day, pnl))
    return job, pd.Series(dict(out))


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive); curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    px = prices.set_index("delivery_utc")
    U = pd.read_parquet(HERE / "out/u_hist.parquet")
    flags = {c: wf_flag(U[c])[0] for c in ("U1", "U2")}
    jobs = [(None, 1.0, k) for k in KS] + [(u, s, k) for u in ("U1", "U2") for s in (0.5, 0.33) for k in KS]
    t0 = time.time(); R = {}
    with Pool(12, initializer=init, initargs=(rec, px, curves, flags)) as pool:
        for job, ser in pool.imap_unordered(settle, jobs):
            R[job] = ser
    print(f"engine {time.time()-t0:.0f}s, days {len(R[(None,1.0,0.02)])} {rec.day.min()}..{rec.day.max()}")
    for k in KS:
        print(f"base H13 (06-23) K{k}: {R[(None,1.0,k)].mean():+.0f}/d")
    for u in ("U1", "U2"):
        fl = flags[u]; idx = R[(None, 1.0, 0.02)].index
        nfl = sum(bool(fl.get(pd.Timestamp(d, tz="UTC"), False)) for d in idx)
        for s in (0.5, 0.33):
            for k in KS:
                d = R[(u, s, k)] - R[(None, 1.0, k)]
                ex5 = d.drop(d.nlargest(5).index).sum()
                mo = d.groupby(pd.to_datetime(d.index).strftime("%Y-%m")).sum()
                print(f"{u} s{s} K{k}: flagged {nfl} d | Δ {d.mean():+.1f}/d t {tstat(d):+.2f} tot {d.sum()/1e3:+.0f}k ex5 {ex5/1e3:+.0f}k mo +{(mo>0).sum()}/−{(mo<0).sum()}")
    # calibration on history
    sp = px["spread"]
    rr = rec[rec.delivery_utc.dt.hour >= 6].copy()
    rr["spread"] = sp.reindex(rr.delivery_utc).to_numpy(); rr = rr.dropna(subset=["spread", "s_hat"])
    rr["err"] = (rr.spread - rr.s_hat).abs()
    de = rr.groupby(rr.delivery_utc.dt.floor("D")).err.mean()
    print("CALIBRATION history (day-level):")
    for u in ("U1", "U2"):
        j = pd.concat([de, U[u]], axis=1, join="inner").dropna(); rho, _ = spearmanr(j[u], j.err); n = len(j)
        f = flags[u].reindex(j.index).fillna(False)
        print(f"  {u} n {n}: Spearman {rho:+.3f} (t {rho*np.sqrt((n-2)/(1-rho**2)):+.2f}); err ratio flagged/rest {j.err[f].mean()/j.err[~f].mean():.2f}")


if __name__ == "__main__":
    main()
