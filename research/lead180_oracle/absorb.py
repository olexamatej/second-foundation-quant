"""How much of our S_hat edge does the market (field) absorb at each cap?

y = fund + resid, fund = sum of dashboard driver components (ex-post error x coefficient), resid = y - fund.
Slope of each part on our gate S_final (live-recomputed for r1/r2 from data/shat_full.parquet, logged for r3).
r1 = 20 MW (2025-01-01..07-30), r2 = 60 MW (to 2026-02-17 where shat_full ends), r3 = 180 MW.
"""
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def panel() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        d = json.loads(Path(f).read_text())
        if not d.get("complete"):
            continue
        for h in d["hours"]:
            if h.get("spread_eur_mwh") is None:
                continue
            c = h.get("spread_components_eur_mwh") or {}
            rows.append(dict(day=d["day"], hour=h["hour_utc"], cap=d["cap_mw"], y=h["spread_eur_mwh"],
                             resid=c.get("residual")))
    P = pd.DataFrame(rows)
    S = pd.read_parquet(ROOT / "data/shat_full.parquet")
    S["hour"] = S.delivery_utc.dt.hour
    S = S[["day", "hour", "s_final"]].rename(columns={"s_final": "shat"})
    H = pd.read_parquet(ROOT / "data/lead180_oracle/hourly.parquet")
    L = H[H.rnd == "r3"][["day", "hour", "shat"]]
    P = P.merge(pd.concat([S[S.day < "2026-11-23"], L]), on=["day", "hour"]).dropna(subset=["shat", "resid"])
    P["rnd"] = np.select([P.day < "2025-07-31", P.day < "2026-11-23"], ["r1_20", "r2_60"], "r3_180")
    P["fund"] = P.y - P.resid
    P["blk"] = pd.cut(P.hour, [-1, 5, 9, 14, 18, 23], labels=["00-05", "06-09", "10-14", "15-18", "19-23"])
    return P


def slopes(g: pd.DataFrame) -> pd.Series:
    b = {v: np.polyfit(g.shat, g[v], 1)[0] for v in ("y", "fund", "resid")}
    # day-clustered t of the y-slope via per-day sum(S*y)/sum(S^2) contributions
    num = (g.shat * g.y).groupby(g.day).sum()
    t = num.mean() / num.std(ddof=1) * np.sqrt(len(num))
    return pd.Series(dict(n=len(g), b_y=b["y"], b_fund=b["fund"], b_resid=b["resid"],
                          absorbed=-b["resid"] / b["fund"], t_Sy=t, corr=np.corrcoef(g.shat, g.y)[0, 1]))


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    P = panel()
    print("=== by round (cap)")
    print(P.groupby("rnd").apply(slopes).round(3).to_string())
    print("\n=== by round x month")
    P["m"] = P.day.str[:7]
    print(P.groupby(["rnd", "m"]).apply(slopes)[["n", "b_y", "b_fund", "b_resid", "absorbed"]].round(2).to_string())
    print("\n=== by round x block")
    print(P.groupby(["rnd", "blk"], observed=True).apply(slopes)[["n", "b_y", "b_fund", "b_resid", "absorbed", "t_Sy"]].round(2).to_string())
