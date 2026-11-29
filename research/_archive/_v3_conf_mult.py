"""Global size multiplier curve q = m·|Ŝ|/(2K) (prices unchanged) + n=10 check for v2 and the closest rules."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).parent))
from _v3_conf_eval import settle, summary
from bot import _v3_conf as c3
from concurrent.futures import ProcessPoolExecutor
D = Path("runs/research/v3_conf"); START = pd.Timestamp("2023-07-01", tz="UTC")

def run_one(a):
    var, L, n, mult, tabw = a
    p = pd.read_parquet(D / f"pred_{var}.parquet"); p["delivery_utc"] = pd.to_datetime(p["delivery_utc"], utc=True)
    m = (p.delivery_utc >= START).to_numpy()
    s = p.s_hat.to_numpy()
    if tabw:  # shrink_w120 with mv lambda 1e-5 from grid 1
        z = np.load(D / f"tab_{var}_{tabw}.npz"); b, sig = z["b"], z["s"]
        se = b * s; q = np.minimum(L, np.abs(se) / (2 * c3.K_REAL + 2e-5 * sig ** 2)); name = f"mv_w{tabw}_l1e-05"
    else:
        se = s; q = np.minimum(L, mult * np.abs(s) / (2 * c3.K_REAL)); name = f"mult{mult}"
    p = p[m].reset_index(drop=True)
    return summary(settle(p, se[m], q[m], n), name) | {"var": var, "L": L, "n": n}

if __name__ == "__main__":
    jobs = [(v, L, 1, mu, None) for v in ("feeds", "nofeeds") for L in (60, 180) for mu in (0.8, 0.9, 1.1, 1.25)]
    jobs += [(v, L, 10, mu, None) for v in ("feeds", "nofeeds") for L in (60, 180) for mu in (0.8, 1.0)]
    jobs += [(v, L, 10, None, 120) for v in ("feeds", "nofeeds") for L in (60, 180)]
    with ProcessPoolExecutor(14) as ex:
        df = pd.DataFrame(list(ex.map(run_one, jobs)))
    df.to_csv(D / "mult.csv", index=False); pd.set_option("display.width", 220)
    for (v, L, n), g in df.groupby(["var", "L", "n"]):
        print(f"\n== {v} @{L} n={n}"); print(g.drop(columns=["var", "L", "n"]).to_string(index=False))
