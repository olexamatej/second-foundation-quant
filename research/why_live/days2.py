"""Follow-up: what drives v2's Ŝ on losing days (final-ridge contributions), and is the day-level
fundamental error predictable from gate info in live? Read-only; run after days.py.

  nice -n 19 .venv/bin/python research/why_live/days2.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import strategy_v2 as sv2  # noqa: E402
from bot.features import DA_WEIGHTS, PROVIDERS  # noqa: E402
import days as D  # noqa: E402

OUT = Path(__file__).parent


def group(name: str) -> str:
    if name == "s_struct":
        return "s_struct"
    if name.startswith("recent_"):
        return "recent"
    if name[0] == "h" and name[1:].isdigit():
        return "hour"
    if any(name.startswith(t + "_forecaster") or name.startswith(t + "_disp") for t in ("solar", "wind", "load")):
        return "prov_dev"
    return "level"  # margin, rl, cf, weekend


def main() -> None:
    pnl = D.load_pnl()
    outlook, fund = D.load_cache()
    hist = v1.history_spreads()
    spreads = pd.concat([hist, pnl[["delivery_utc", "spread"]]]).drop_duplicates("delivery_utc", keep="last")
    t_end = int(core.training_arrays()["t"].max()) + 1
    m = core.fitted(t_end, False, sv2.LAM)
    beta, mu, sd = m["final"]
    names = m["F_names"] + ["s_struct"]
    rows = []
    for day in sorted(pnl["day"].unique()):
        if day < D.START:
            continue
        products = [str(t) for t in pd.date_range(day, periods=24, freq="h", tz="UTC")]
        if not all(pd.Timestamp(p) in outlook.index for p in products):
            continue
        gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
        o = outlook.loc[pd.to_datetime(products, utc=True)]
        brief = {"products": products, "outlook": json.loads(o.reset_index(drop=True).to_json(orient="records"))}
        dayf = sv2.day_frame(brief, spreads[spreads["delivery_utc"] < gate])
        F = v1.features(dayf, v1.providers(dayf.columns)).reindex(columns=m["F_names"]).to_numpy()
        I = core.imbalance_features(core.with_da_view(dayf), []).reindex(columns=m["I_names"]).to_numpy()
        ss = m["c"][0] + sum(m["c"][k + 1] * v1.ridge_predict(mm, I) for k, mm in enumerate(m["imb"]))
        X = np.column_stack([F, ss])
        contrib = ((X - mu) / sd) * beta
        g = pd.DataFrame(contrib, columns=names).T.groupby(group).sum().T.mean()
        g["s_hat"] = contrib.sum(1).mean()
        g["recent_d7"] = dayf["recent_d7"].iloc[0]
        g["recent_h14"] = dayf["recent_h14"].mean()
        g["day"] = day
        rows.append(g)
    C = pd.DataFrame(rows).set_index("day")
    pd.set_option("display.width", 200)
    print("v2 (no-extras) final ridge: day-mean contribution by feature group, EUR/MWh")
    print(C.round(1).to_string())
    C.to_csv(OUT / "days_shat_groups.csv")

    # gate predictability of the day-level wind/load error in live (42 days, tiny sample)
    Fd = pd.read_csv(OUT / "fund_hourly_all.csv", parse_dates=["delivery_utc"]).set_index("delivery_utc")
    for tech in ("wind", "load", "solar"):
        Fd[f"{tech}_da"] = sum(w * Fd[f"{tech}_{p}"] for w, p in zip(DA_WEIGHTS[tech], PROVIDERS))
        Fd[f"{tech}_mean"] = Fd[[f"{tech}_{p}" for p in PROVIDERS]].mean(1)
        Fd[f"{tech}_meanvsda"] = Fd[f"{tech}_mean"] - Fd[f"{tech}_da"]
    day = Fd.index.floor("D")
    dd = Fd.groupby(day).mean(numeric_only=True)
    dd = dd[Fd.groupby(day).size() >= 20]
    dd["spread_lag2"] = dd["spread_eur_mwh"].shift(2)
    dd["c_load_lag2"] = dd["c_load"].shift(2)
    dd["c_wind_lag2"] = dd["c_wind"].shift(2)
    print("\nlive day-level correlations (n≈42):")
    for y, xs in (("c_wind", ["wind_meanvsda", "wind_da", "c_wind_lag2", "spread_lag2"]),
                  ("c_load", ["load_meanvsda", "load_da", "c_load_lag2", "spread_lag2"]),
                  ("spread_eur_mwh", ["spread_lag2", "c_load_lag2", "c_wind_lag2"])):
        print(" ", y, {x: round(dd[[y, x]].dropna().corr().iloc[0, 1], 2) for x in xs})
    print("  spread AR1 (day), lag2:", round(dd["spread_eur_mwh"].autocorr(1), 2), round(dd["spread_eur_mwh"].autocorr(2), 2))

    # history: is a 6-week mean wind error of −234 MW unusual? monthly means of actual − DA view
    hf = core.history_frame().dropna(subset=["spread_eur_mwh"])
    e = (hf["wind_mw"] - hf["wind_da"]).groupby(hf.index.to_period("M")).mean()
    el = (hf["demand_mw"] - hf["load_da"]).groupby(hf.index.to_period("M")).mean()
    sp = hf["spread_eur_mwh"].groupby(hf.index.to_period("M")).mean()
    print("\nhistory monthly wind err MW: mean %.0f sd %.0f min %.0f (%s); load err mean %.0f sd %.0f max %.0f (%s)" % (
        e.mean(), e.std(), e.min(), e.idxmin(), el.mean(), el.std(), el.max(), el.idxmax()))
    print("history months with mean spread > +15:", list(sp[sp > 15].round(1).items()))
    li = Fd["wind_mw"] - Fd["wind_da"]
    print("live wind err by half: ", li.groupby(Fd.index.to_period("M")).mean().round(0).to_dict(),
          "load:", (Fd["demand_mw"] - Fd["load_da"]).groupby(Fd.index.to_period("M")).mean().round(0).to_dict())
    hs = hf["spread_eur_mwh"].groupby(hf.index.floor("D")).mean()
    print("history day-mean spread AR1 %.2f, sd %.1f; live day spread mean %.1f sd %.1f" % (
        hs.autocorr(1), hs.std(), dd["spread_eur_mwh"].mean(), dd["spread_eur_mwh"].std()))


if __name__ == "__main__":
    main()
