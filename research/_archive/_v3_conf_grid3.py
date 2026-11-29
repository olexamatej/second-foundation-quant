"""Bod 2 round 3: skip/scale hours by trailing OOS per-hour correlation or trailing per-hour v2 PnL (walk-forward)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).parent))
from _v3_conf_eval import settle, summary
from bot import _v3_conf as c3
from concurrent.futures import ProcessPoolExecutor

D = Path("runs/research/v3_conf"); START = pd.Timestamp("2023-07-01", tz="UTC")

def load(var):
    p = pd.read_parquet(D / f"pred_{var}.parquet"); p["delivery_utc"] = pd.to_datetime(p["delivery_utc"], utc=True); return p

def corr_stats(var, w):
    f = D / f"corr_{var}_{w}.npy"
    if f.exists(): return np.load(f)
    p = load(var); t = p.delivery_utc; H = t.dt.hour.to_numpy(); out = np.full(len(p), np.nan)
    ok = np.isfinite(p.spread.to_numpy())
    x_all, y_all = p.s_hat.to_numpy(), p.spread.to_numpy()
    for gate, idx in p.groupby("gate_utc").groups.items():
        g = pd.Timestamp(gate)
        if g < START - pd.Timedelta(hours=12): continue
        sel = ((t + pd.Timedelta(hours=1) <= g) & (t >= g - pd.Timedelta(days=w))).to_numpy() & ok
        x, y, h = x_all[sel], y_all[sel], H[sel]
        c = np.array([np.corrcoef(x[h == k], y[h == k])[0, 1] if (h == k).sum() > 5 else np.nan for k in range(24)])
        out[idx] = c[H[idx]]
    np.save(f, out); return out

def run_one(args):
    var, L, n, name, kw = args
    p = load(var); c = corr_stats(var, kw["window"])
    m = (p.delivery_utc >= START).to_numpy(); p = p[m].reset_index(drop=True); c = np.nan_to_num(c[m], nan=0.3)
    s = p.s_hat.to_numpy(); q = np.minimum(L, np.abs(s) / (2 * c3.K_REAL))
    if kw["rule"] == "skip": q = np.where(c < kw["c"], 0.0, q)
    elif kw["rule"] == "scale": q = q * np.clip(c / kw["c"], 0.0, 1.0)
    return summary(settle(p, s, q, n), name) | {"var": var, "L": L}

RULES = {}
for w in (30, 60, 120):
    for cc in (0.0, 0.1):
        RULES[f"skip_corr_w{w}_c{cc}"] = {"rule": "skip", "window": w, "c": cc}
    RULES[f"scale_corr_w{w}_c0.2"] = {"rule": "scale", "window": w, "c": 0.2}

if __name__ == "__main__":
    with ProcessPoolExecutor(6) as ex:
        list(ex.map(corr_stats, ["feeds"] * 3 + ["nofeeds"] * 3, [30, 60, 120] * 2))
    jobs = [(v, L, 1, k, kw) for v in ("feeds", "nofeeds") for L in (60, 180) for k, kw in RULES.items()]
    with ProcessPoolExecutor(12) as ex:
        df = pd.DataFrame(list(ex.map(run_one, jobs)))
    df.to_csv(D / "grid3.csv", index=False); pd.set_option("display.width", 220)
    for (v, L), g in df.groupby(["var", "L"]):
        print(f"\n== {v} @{L}"); print(g.drop(columns=["var", "L"]).to_string(index=False))
