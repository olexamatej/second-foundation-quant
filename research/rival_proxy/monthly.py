"""Monthly proxy vs v2rs on history (550 d, 2023-07..2024-12), per cap. Prints markdown tables -> out/monthly.md.

  .venv/bin/python research/rival_proxy/monthly.py
"""
from pathlib import Path

import pandas as pd

R = Path(__file__).resolve().parent / "out"
SOL = Path(__file__).resolve().parents[1] / "solar180" / "out"
TEAMS = ["Els", "Mixstars", "Pastikari", "aLLMonds", "gex"]


def daily(L: int, fam: str) -> pd.DataFrame:
    us = R / "hist_v2rs_20.parquet" if L == 20 else SOL / f"hours_agg20_0.5_on_{L}.parquet"
    cols = {"v2rs": pd.read_parquet(us).groupby("day")["pnl"].sum()}
    for t in TEAMS:
        cols[t] = pd.read_parquet(R / f"hist_{t}_{fam}_{L}.parquet").groupby("day")["pnl"].sum()
    return pd.DataFrame(cols).dropna()


def main():
    out = []
    for fam in ("d", "c"):
        for L in (20, 60, 180):
            D = daily(L, fam)
            m = (D.groupby(D.index.str[:7]).sum() / 1e3).round(0).astype(int)
            m["v2rs−best"] = m["v2rs"] - m[TEAMS].max(axis=1)
            tot = (D.sum() / 1e3).round(0)
            out.append(f"\n### fam {fam} @ {L} MW (k EUR), total v2rs {tot['v2rs']:.0f}k | " +
                       " ".join(f"{t} {tot[t]:.0f}k" for t in TEAMS) +
                       f" | days v2rs>all {(D['v2rs'] > D[TEAMS].max(axis=1)).mean():.2f}\n")
            out.append(m.to_string())
    txt = "\n".join(out)
    (R / "monthly.md").write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
