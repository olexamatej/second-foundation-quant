"""Bod 2 round 2: calibration with intercept, slope up to 1.5, partial shrink, global slope (walk-forward)."""
import sys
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

def stats(p, window):
    """Walk-forward per-row: b_h (no intercept, unclipped), mean resid m_h, OLS a_h/b1_h, global b, sigma_h."""
    out = {k: np.full(len(p), np.nan) for k in ("b", "m", "a1", "b1", "bg", "sig")}
    t = p.delivery_utc; hr_all = t.dt.hour.to_numpy()
    ok_all = np.isfinite(p.spread.to_numpy()) & np.isfinite(p.s_hat.to_numpy())
    for gate, idx in p.groupby("gate_utc").groups.items():
        g = pd.Timestamp(gate)
        if g < START - pd.Timedelta(hours=12): continue
        sel = ((t + pd.Timedelta(hours=1) <= g) & (t >= g - pd.Timedelta(days=window))).to_numpy() & ok_all
        x, y, h = p.s_hat.to_numpy()[sel], p.spread.to_numpy()[sel], hr_all[sel]
        bg = (x * y).sum() / (x * x).sum()
        b = np.array([(x[h == k] * y[h == k]).sum() / (x[h == k] ** 2).sum() for k in range(24)])
        m = np.array([(y[h == k] - x[h == k]).mean() for k in range(24)])
        a1 = np.zeros(24); b1 = np.ones(24)
        for k in range(24):
            xx, yy = x[h == k], y[h == k]
            if len(xx) > 10 and xx.std() > 0:
                b1[k] = np.cov(xx, yy)[0, 1] / xx.var(ddof=1); a1[k] = yy.mean() - b1[k] * xx.mean()
        sig = np.array([np.sqrt(((y[h == k] - x[h == k]) ** 2).mean()) for k in range(24)])
        hr = hr_all[idx]
        for k, v in (("b", b), ("m", m), ("a1", a1), ("b1", b1), ("sig", sig)):
            out[k][idx] = v[hr]
        out["bg"][idx] = bg
    return out

def get_stats(var, w):
    f = D / f"st_{var}_{w}.npz"
    if f.exists():
        return dict(np.load(f))
    st = stats(load(var), w); np.savez(f, **st); return st

def run_one(args):
    var, L, n, name, kw = args
    p = load(var); w = kw.get("window", 120); st = get_stats(var, w)
    m = (p.delivery_utc >= START).to_numpy()
    p = p[m].reset_index(drop=True); st = {k: np.nan_to_num(v[m], nan=(1.0 if k.startswith("b") else 0.0)) for k, v in st.items()}
    s = p.s_hat.to_numpy(); K = kw.get("K", c3.K_REAL); lo, hi = kw.get("lo", 0.0), kw.get("hi", 1.0)
    r = kw["rule"]
    if r == "v2": se = s
    elif r == "bias": se = s + kw["a"] * st["m"]
    elif r == "ols": se = st["a1"] * kw.get("a", 1.0) + np.clip(st["b1"], lo, hi) * s
    elif r == "bglob": se = np.clip(st["bg"], lo, hi) * s
    elif r == "partial": se = (1 - kw["al"] * (1 - np.clip(st["b"], lo, hi))) * s
    elif r == "mix": se = np.clip(0.5 * st["b"] + 0.5 * st["bg"], lo, hi) * s
    elif r == "partial_bias": se = (1 - kw["al"] * (1 - np.clip(st["b"], lo, hi))) * s + kw["a"] * st["m"]
    q = np.minimum(L, np.abs(se) / (2 * K))
    h = settle(p, se, q, n)
    return summary(h, name) | {"var": var, "L": L, "n": n}

RULES = {"v2": {"rule": "v2"}}
for w in (30, 60, 120):
    for a in (0.5, 1.0):
        RULES[f"bias_w{w}_a{a}"] = {"rule": "bias", "window": w, "a": a}
for w in (120, 240):
    RULES[f"ols_w{w}"] = {"rule": "ols", "window": w, "lo": 0.3, "hi": 1.5}
    RULES[f"bglob_w{w}"] = {"rule": "bglob", "window": w, "lo": 0.5, "hi": 1.5}
    RULES[f"mix_w{w}"] = {"rule": "mix", "window": w, "lo": 0.5, "hi": 1.5}
    for al in (0.5,):
        RULES[f"partial_w{w}_al{al}_hi1.5"] = {"rule": "partial", "window": w, "al": al, "lo": 0.0, "hi": 1.5}
        RULES[f"partial_w{w}_al{al}_hi1"] = {"rule": "partial", "window": w, "al": al, "lo": 0.0, "hi": 1.0}
RULES["partial_bias_w60"] = {"rule": "partial_bias", "window": 60, "al": 0.5, "a": 0.5, "lo": 0.0, "hi": 1.5}

if __name__ == "__main__":
    for var in ("feeds", "nofeeds"):
        ws = sorted({kw.get("window", 120) for kw in RULES.values()})
        with ProcessPoolExecutor(6) as ex:
            list(ex.map(get_stats, [var] * len(ws), ws))
    jobs = [(v, L, 1, k, kw) for v in ("feeds", "nofeeds") for L in (60, 180) for k, kw in RULES.items()]
    with ProcessPoolExecutor(12) as ex:
        res = list(ex.map(run_one, jobs))
    df = pd.DataFrame(res); df.to_csv(D / "grid2.csv", index=False)
    pd.set_option("display.width", 220)
    for (v, L), g in df.groupby(["var", "L"]):
        print(f"\n== {v} @{L} MW n=1"); print(g.drop(columns=["var", "L", "n"]).to_string(index=False))
