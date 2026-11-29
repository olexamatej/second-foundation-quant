"""60 MW phase: PnL of the status-quo book by delivery hour and of books without / against the night block.

Book proxy: q = clip(S-hat / (2·0.0195), ±60) per hour (bot.strategy_v2rs sizing), PnL = q·(S + K·own − K·q) with
K = 0.028 EUR/MWh per MW (research/live_impact: DA +0.0086, realised −0.0195), i.e. the realised spread with our
own flow swapped for q. Paired per-day comparison against the full book.

Run: uv run python research/scripts/live_impact/night_block.py   (after crowd_table.py wrote out/crowd_table.pkl)
"""

from pathlib import Path

import numpy as np
import pandas as pd

K, K_SIZE, CAP = 0.028, 0.0195, 60.0
PERIODS = [("07-31", "08-15"), ("08-16", "09-15"), ("09-16", "10-09"), ("10-10", "11-08"), ("11-09", "11-30")]


def books(g: pd.DataFrame) -> dict[str, pd.Series]:
    sq = np.clip(g.s_hat / (2 * K_SIZE), -CAP, CAP)

    def hrs(a: int, b: int) -> pd.Series:
        return g.hr.between(a, b) if a <= b else (g.hr >= a) | (g.hr <= b)

    return {
        "full": sq,
        "off 00-05": sq.where(~hrs(0, 5), 0),
        "off 23-05": sq.where(~hrs(23, 5), 0),
        "off 22-05": sq.where(~hrs(22, 5), 0),
        "off 21-06": sq.where(~hrs(21, 6), 0),
        "off 01-05": sq.where(~hrs(1, 5), 0),
        "fade 0.25 00-05": sq.where(~hrs(0, 5), -0.25 * sq),
        "fade 0.5 00-05": sq.where(~hrs(0, 5), -0.5 * sq),
        "fade 1 00-05": sq.where(~hrs(0, 5), -sq),
        "buys only": sq.clip(lower=0),
        "buys only, off 00-05": sq.clip(lower=0).where(~hrs(0, 5), 0),
        "long 60 all hours": pd.Series(CAP, index=g.index),
    }


def main() -> None:
    pd.set_option("display.width", 250)
    tab = pd.read_pickle(Path(__file__).resolve().parents[2] / "live_impact" / "out" / "crowd_table.pkl")
    g = tab[tab.d >= "2025-07-31"].dropna(subset=["S", "s_hat"]).copy()
    snt = g.S + K * g.own
    pnl = pd.DataFrame({k: (q * (snt - K * q)).groupby(g.d).sum() for k, q in books(g).items()})
    pnl["actual"] = (g.own * g.S).groupby(g.d).sum()
    rows = {}
    for k in pnl:
        r = {f"{a}..{b}": round(pnl.loc[f"2025-{a}":f"2025-{b}", k].mean()) for a, b in PERIODS}
        d = pnl[k] - pnl["full"]
        r |= {"all": round(pnl[k].mean()), "t_vs_full": round(d.mean() / (d.std() / np.sqrt(len(d)) + 1e-9), 2),
              "ex_top5": round(d.drop(d.abs().nlargest(5).index).mean()), "win_days": round((d > 0).mean(), 2)}
        d = pnl[k] - pnl["off 00-05"]
        r["t_vs_off"] = round(d.mean() / (d.std() / np.sqrt(len(d)) + 1e-9), 2)
        rows[k] = r
    print(f"{g.d.nunique()} days {g.d.min()}..{g.d.max()}, EUR/day")
    print(pd.DataFrame(rows).T.to_string())
    sq = books(g)["full"]
    by_hr = pd.DataFrame({"full": (sq * (snt - K * sq)).groupby(g.hr).sum() / g.d.nunique(),
                          "hit": (np.sign(g.s_hat) == np.sign(g.S)).groupby(g.hr).mean(),
                          "corr_S": g.groupby("hr").apply(lambda x: x.s_hat.corr(x.S)),
                          "corr_others": g.groupby("hr").apply(lambda x: x.s_hat.corr(x.others))})
    print(by_hr.round(2).T.to_string())


if __name__ == "__main__":
    main()
