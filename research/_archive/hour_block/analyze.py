"""Summarise hour-block variants vs base (v2rs) on live replay and history -> out/results.md / results.csv."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import hb  # noqa: E402

OUT = Path(__file__).parent / "out"


def t_stat(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return float(x.mean() / sd * np.sqrt(len(x))) if sd > 0 else 0.0


def summarise(R: pd.DataFrame, src: str, windows: dict) -> list[dict]:
    R = R.assign(block=hb.BLOCK_OF[R["hour"].to_numpy()])
    daily = R.groupby(["mw", "variant", "day"])["pnl"].sum().unstack("variant")
    blk = R.groupby(["mw", "variant", "block", "day"])["pnl"].sum().unstack("variant")
    rows = []
    for w, (lo, hi) in windows.items():
        for mw in sorted(R["mw"].unique()):
            D = daily.loc[mw]
            D = D[(D.index >= lo) & (D.index < hi)]
            Bw = blk.loc[mw]
            Bw = Bw[(Bw.index.get_level_values("day") >= lo) & (Bw.index.get_level_values("day") < hi)]
            for v in hb.VARIANTS:
                if v == "base":
                    continue
                d = (D[v] - D["base"]).to_numpy()
                bd = (Bw[v] - Bw["base"]).groupby(level="block").sum()
                rows.append({"src": src, "window": w, "mw": int(mw), "variant": v, "days": len(D),
                             "base_k": D["base"].sum() / 1e3, "delta_k": d.sum() / 1e3, "t": t_stat(d),
                             "win%": 100 * (d > 0).mean(),
                             **{f"d_{b}_k": bd.get(b, 0.0) / 1e3 for b in hb.BLOCKS},
                             "worst_base_k": D["base"].min() / 1e3, "worst_var_k": D[v].min() / 1e3})
    return rows


def main() -> None:
    L = pd.read_parquet(OUT / "live.parquet")
    H = pd.concat([pd.read_parquet(p) for p in sorted(OUT.glob("h_*.parquet"))], ignore_index=True)
    rows = summarise(L, "live", {"all": ("2025-01-01", "2026"), "jan-feb": ("2025-01-01", "2025-03-01"),
                                 "mar+": ("2025-03-01", "2026"), "04-02..04-13": ("2025-04-02", "2025-04-14")})
    rows += summarise(H, "hist", {"all": ("2023", "2025-01-01"), "spring24 MAM": ("2024-03-01", "2024-06-01"),
                                  "spring23+24 MAM": ("2023-03-01", "2024-06-01"),
                                  "recent 90d": ("2024-10-03", "2025-01-01")})
    T = pd.DataFrame(rows)
    T = T[~((T["window"] == "spring23+24 MAM"))] if H["day"].min() > "2023-05-31" else T
    T.round(2).to_csv(OUT / "results.csv", index=False)
    with open(OUT / "results.md", "w") as f:
        for (src, w), g in T.groupby(["src", "window"], sort=False):
            f.write(f"\n### {src} — {w} ({g['days'].iloc[0]} days)\n\n```\n")
            f.write(g.drop(columns=["src", "window", "days"]).round(1).to_string(index=False) + "\n```\n")
    print((OUT / "results.md").read_text())


if __name__ == "__main__":
    main()
