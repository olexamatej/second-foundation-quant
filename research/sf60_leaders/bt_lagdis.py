"""History (550 d gate engine, research/leaders60/bt.py settle = DA-curve re-clear via bot._v2_backtest.clear_book + self-impact)
of 'lagdis<f>': v2rs book × f for the whole day when sign(Σ_h Ŝ_h) != sign(am1), am1 = Σ spread of D−1 00–11 UTC hours
settled before the gate.  nice -n 19 uv run python -I research/sf60_leaders/bt_lagdis.py --out research/sf60_leaders/out/bt
"""
import argparse, json, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
import importlib.util  # noqa: E402
sys.path.insert(0, str(ROOT / "research/crowd180"))
_spec = importlib.util.spec_from_file_location("leaders60_bt", ROOT / "research/leaders60/bt.py")
L = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(L)  # noqa: E402

def am1_by_day(prices):
    p = prices[prices["spread"].notna()]
    out = {}
    for day, gate in prices.groupby("delivery_day")["gate_utc"].first().items():
        d1 = pd.Timestamp(day) - pd.Timedelta(days=1)
        k = p[(p["delivery_utc"] >= d1.tz_localize(p["delivery_utc"].dt.tz)) & (p["delivery_utc"].dt.hour <= 11)
              & (p["delivery_utc"] < d1.tz_localize(p["delivery_utc"].dt.tz) + pd.Timedelta(hours=12)) & (p["end_utc"] <= gate)]
        out[str(day)[:10]] = float(k["spread"].sum()) if len(k) else np.nan
    return out

def job(args):
    f, limit, rec_day = args
    rec = L._G["rec"]
    keep = rec if f is None else rec[rec["day"].map(lambda d: not rec_day.get(d, False))]
    L._G["rec"] = keep
    _, _, d = L.settle(("base", limit, 10))
    L._G["rec"] = rec
    return d

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, required=True); ap.add_argument("--limit", type=float, default=60.0)
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = L.bk.newest_archive(L.bk.DEFAULT_HISTORY)
    prices = L.bk.load_prices(archive)
    curves = L.load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feats = L.features(prices, rec["delivery_utc"])
    px = prices.set_index("delivery_utc")
    am1 = am1_by_day(prices)
    rec["day"] = rec["day"].astype(str).str[:10] if "day" in rec else rec["delivery_utc"].dt.strftime("%Y-%m-%d")
    net = rec.groupby("day")["s_hat"].sum()
    dis = {d: bool(np.isfinite(am1.get(d, np.nan)) and np.sign(net[d]) != np.sign(am1[d])) for d in net.index}
    print("disagree share", round(np.mean(list(dis.values())), 3), flush=True)
    L._init(rec, px, curves, feats, 0.0195)
    base = job((None, a.limit, dis)); drop = job((0.0, a.limit, dis))   # f=0 drops disagree days (no orders)
    m = base.merge(drop, on="day", how="left", suffixes=("_b", "_0")).fillna(0.0)
    a.out.mkdir(parents=True, exist_ok=True); m.to_csv(a.out / f"lagdis_{a.limit:g}.csv", index=False)
    for f in (0.0, 0.5):
        alt = m.pnl_b + (1 - f) * (m.pnl_0 - m.pnl_b)   # linear in f (approx: ignores self-impact nonlinearity at f=0.5)
        dd = alt - m.pnl_b; n = len(dd); t = dd.mean() / (dd.std(ddof=1) / np.sqrt(n))
        x = dd.drop(dd.abs().nlargest(5).index); tx = x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
        print(json.dumps({"f": f, "limit": a.limit, "days": n, "base": round(m.pnl_b.sum()), "delta": round(dd.sum()), "t": round(t, 2),
                          "ex_top5_delta": round(x.sum()), "ex_top5_t": round(tx, 2)}), flush=True)

if __name__ == "__main__":
    main()
