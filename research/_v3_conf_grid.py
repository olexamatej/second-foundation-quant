"""Bod 2: walk-forward grid of confidence-sizing rules vs v2 (tables from OOS residuals before each gate)."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).parent))
from _v3_conf_eval import settle, summary
from bot import _v3_conf as c3
from concurrent.futures import ProcessPoolExecutor

D = Path("runs/research/v3_conf")
START = pd.Timestamp("2023-07-01", tz="UTC")

def load(var):
    p = pd.read_parquet(D / f"pred_{var}.parquet"); p["delivery_utc"] = pd.to_datetime(p["delivery_utc"], utc=True)
    return p

def tables(p, window):
    """Per-day b, sigma arrays aligned to rows of p (walk-forward, asof = day's gate)."""
    b = np.ones(len(p)); s = np.full(len(p), 40.0)
    for gate, idx in p.groupby("gate_utc").groups.items():
        if pd.Timestamp(gate) < START - pd.Timedelta(hours=12): continue
        tab = c3.conf_table(p, pd.Timestamp(gate), window)
        hr = p.loc[idx, "delivery_utc"].dt.hour.to_numpy()
        b[idx] = tab["b"].to_numpy()[hr]; s[idx] = tab["sigma"].to_numpy()[hr]
    return b, s

def run_one(args):
    var, L, n, name, kw = args
    p = load(var); p = p
    win = kw.get("window", 120)
    cache = D / f"tab_{var}_{win}.npz"
    if cache.exists():
        z = np.load(cache); b, sig = z["b"], z["s"]
    else:
        b, sig = tables(p, win); np.savez(cache, b=b, s=sig)
    m = (p.delivery_utc >= START).to_numpy()
    p, b, sig = p[m].reset_index(drop=True), b[m], sig[m]
    s_hat = p.s_hat.to_numpy()
    rule = kw.get("rule")
    K = kw.get("K", c3.K_REAL)
    if rule == "v2":
        s_eff, q = s_hat, np.minimum(L, np.abs(s_hat) / (2 * c3.K_REAL))
    else:
        bb = b if kw.get("shrink", True) else np.ones_like(b)
        bb = np.clip(bb * kw.get("bmul", 1.0), 0, 1)
        s_eff = bb * s_hat
        q = np.minimum(L, np.abs(s_eff) / (2 * K + 2 * kw.get("lam", 0.0) * sig ** 2))
        if kw.get("z"):
            q = np.where(np.abs(s_hat) / sig < kw["z"], 0.0, q)
        if kw.get("price_from_shat"):
            s_eff = s_hat
    h = settle(p, s_eff, q, n)
    return summary(h, f"{var}|{L}|{n}|{name}") | {"var": var, "L": L, "n": n, "name": name}

if __name__ == "__main__":
    for var in ("feeds", "nofeeds"):
        for w in (60, 120, 240):
            if not (D / f"tab_{var}_{w}.npz").exists():
                p = load(var); b, s = tables(p, w); np.savez(D / f"tab_{var}_{w}.npz", b=b, s=s)
    rules = {"v2": {"rule": "v2"}}
    for w in (60, 120, 240):
        rules[f"shrink_w{w}"] = {"window": w}
    for K in (0.028, 0.039):
        rules[f"noshrink_K{K}"] = {"shrink": False, "K": K}
        rules[f"shrink_w120_K{K}"] = {"window": 120, "K": K}
    for lam in (2e-6, 5e-6, 1e-5):
        rules[f"mv_w120_l{lam:g}"] = {"window": 120, "lam": lam}
    for z in (0.1, 0.2, 0.3):
        rules[f"skip_w120_z{z}"] = {"window": 120, "z": z}
        rules[f"skip_noshrink_z{z}"] = {"shrink": False, "z": z}
    jobs = [(v, L, n, k, kw) for v in ("feeds", "nofeeds") for L in (60, 180) for n in (1,) for k, kw in rules.items()]
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(run_one, jobs))
    df = pd.DataFrame(res).drop(columns=["rule"])
    df.to_csv(D / "grid.csv", index=False)
    pd.set_option("display.width", 220)
    for (v, L), g in df.groupby(["var", "L"]):
        print(f"\n== {v} @{L} MW n=1"); print(g.drop(columns=["var", "L", "n"]).to_string(index=False))
