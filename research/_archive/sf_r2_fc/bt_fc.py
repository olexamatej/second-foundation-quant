"""(c) Ŝ correction Ŝ' = Ŝ + k·z(f) on the leaders60 gate engine (550 d, DA re-clear + self-impact), book = H13
(research/sf60_fills/books.py). z = feature / history SD. Gate-legal: f from pre-gate forecast runs only.
  python bt_fc.py res_dod -1 -2 -3"""
import glob, sys, json
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT/"research/sf60_fills"))
from bot import backtest as bk
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book
from books import book
KREAL = 0.0195
G = {}
def init(rec, px, curves): G.update(rec=rec, px=px, curves=curves)
def run(job):
    name, col = job; rec, px, curves = G["rec"], G["px"], G["curves"]; out = []
    for day, g in rec.groupby("day", sort=True):
        pnl = 0.0
        for t, s, d in zip(g.delivery_utc, g[col], g.d_hat + g["shift"]):
            cv = curves.get(t)
            if cv is None or t not in px.index or not np.isfinite(px.at[t, "realised"]): continue
            ob = book("H13", s, d, 60.0, 10)
            if not ob: continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            pnl += net * ((px.at[t, "realised"] - KREAL * net) - (px.at[t, "da"] + p - base))
        out.append({"day": day, "pnl": pnl})
    return name, pd.DataFrame(out)
if __name__ == "__main__":
    feat, ks = sys.argv[1], [float(x) for x in sys.argv[2:]]
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT/"runs/research/sizing/rec_*.parquet")))]).drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    hf = pd.read_parquet(ROOT/"data/live_forecasts/hist_feat.parquet")[feat]
    z = (hf / hf.std()).reindex(rec.delivery_utc).fillna(0).to_numpy()
    rec["base"] = rec.s_hat
    for k in ks: rec[f"k{k:g}"] = rec.s_hat + k * z
    archive = bk.newest_archive(bk.DEFAULT_HISTORY); px = bk.load_prices(archive).set_index("delivery_utc")
    curves = load_curves(archive); curves = {t: curves[t] for t in rec.delivery_utc if t in curves}
    jobs = [("base", "base")] + [(f"k{k:g}", f"k{k:g}") for k in ks]
    with Pool(6, initializer=init, initargs=(rec, px, curves)) as pool:
        res = dict(pool.imap_unordered(run, jobs))
    b = res["base"].set_index("day").pnl; rows = []
    for n, d in res.items():
        x = d.set_index("day").pnl; dd = (x - b).dropna()
        rows.append(dict(variant=n, total_k=x.sum()/1e3, delta_k=dd.sum()/1e3, t=dd.mean()/dd.std(ddof=1)*np.sqrt(len(dd)) if dd.std() > 0 else 0,
                         ex_top5_k=(dd.sum() - dd.nlargest(5).sum())/1e3, days=len(dd)))
    R = pd.DataFrame(rows).round(2); print(R.to_string(index=False)); R.to_csv(ROOT/f"research/sf_r2_fc/bt_{feat}.csv", index=False)
    pd.DataFrame({n: d.set_index("day").pnl for n, d in res.items()}).to_csv(ROOT/f"research/sf_r2_fc/bt_{feat}_daily.csv")
