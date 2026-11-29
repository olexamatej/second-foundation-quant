"""Cross-section of all 21 teams: robust day-tilt loadings (MW per SD) in r2 and r3
vs their PnL. Answers why r2 leaders are not r3 leaders.
Loading of x: b in PnL ~ 1 + S + |S| + z_x*S (one x at a time; s_hat jointly for others)."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
O = ROOT / "data/lead180_fund"
XS = ["s_hat", "thermal_ann", "fund_deveq", "resid_load", "solar_lvl", "load_dev4"]


def loads(era):
    d = pd.read_parquet(O / f"{era}_daily_used.parquet")
    F = pd.read_parquet(O / f"{era}_feats.parquet").loc[d.index]
    Z = (F - F.mean()) / F.std()
    S = d.S.values
    out = {}
    for c in [c for c in d.columns if c.startswith("pnl:") and c not in ("pnl:LEAD4", "pnl:FIELD", "pnl:ORACLE_DAY")]:
        y = d[c].values
        row = {"pnl_k": np.nansum(y) / 1e3}
        for x in XS:
            cols = [np.ones(len(S)), S, np.abs(S), Z[x].values * S]
            if x != "s_hat":
                cols.insert(3, Z["s_hat"].values * S)
            M = np.column_stack(cols)
            ok = np.isfinite(y)
            b, *_ = np.linalg.lstsq(M[ok], y[ok], rcond=None)
            row[x] = b[-1]
        out[c[4:]] = row
    return pd.DataFrame(out).T


def main():
    a, b = loads("r2"), loads("r3")
    t = a.add_suffix("_r2").join(b.add_suffix("_r3")).sort_values("pnl_k_r3", ascending=False)
    with pd.option_context("display.float_format", "{:,.1f}".format, "display.width", 250):
        print(t.to_string())
    print("\ncross-team corr with r3 PnL (n=21):")
    for c in t.columns:
        if c != "pnl_k_r3":
            print(f"  {c:16s} {np.corrcoef(t[c], t.pnl_k_r3)[0, 1]:+.2f}")
    print("\ncross-team corr with r2 PnL:")
    for x in XS:
        print(f"  {x+'_r2':16s} {np.corrcoef(t[x + '_r2'], t.pnl_k_r2)[0, 1]:+.2f}")
    print(f"\nr2 vs r3 PnL rank corr: {t.pnl_k_r2.rank().corr(t.pnl_k_r3.rank()):+.2f}")
    print(f"s_hat loading r3/r2 ratio median: {(t.s_hat_r3 / t.s_hat_r2).median():.2f}")


if __name__ == "__main__":
    main()
