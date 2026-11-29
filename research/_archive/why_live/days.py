"""Why does live v2 lose on some days? Read-only offline analysis (no API calls, no bot edits).

Inputs: runs/live/pnl.jsonl (our orders/fills per hour), research/scripts/live_impact/cache/data_*.json
(released outlook / market / realised fundamentals, through 2025-02-12), runs/diag_d (full gate feeds 01-24..26),
history archive (via bot._v2_core).
Outputs: research/why_live/days_hourly.csv, days_daily.csv, printed tables.

  nice -n 19 .venv/bin/python research/why_live/days.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import strategy_v2 as sv2  # noqa: E402
from bot.features import DA_WEIGHTS, PROVIDERS, SPREAD_PER_MW  # noqa: E402

OUT = Path(__file__).parent
CACHE = ROOT / "research/scripts/live_impact/cache"
DIAG = ROOT / "runs/diag_d"
C0 = -0.80
START = "2025-01-20"


def load_pnl() -> pd.DataFrame:
    last = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        last[r["day"]] = r  # last revision wins
    rows = []
    for day, r in last.items():
        for h in r["hours"]:
            rows.append({"day": day, "strategy": r["strategy"],
                         "delivery_utc": pd.Timestamp(f"{day} {h['hour']}:00", tz="UTC"),
                         "side": h["side"], "price": h["price"], "mw": h["mw"], "filled": h["filled"],
                         "da": h["da"], "realised": h["realised"], "pnl": h["pnl"]})
    p = pd.DataFrame(rows)
    p["spread"] = p["realised"] - p["da"]
    p["sgn"] = np.where(p["side"] == "buy", 1.0, -1.0)
    return p


def load_cache() -> tuple[pd.DataFrame, pd.DataFrame]:
    outl, fund = [], []
    for f in sorted(CACHE.glob("data_*.json")):
        d = json.loads(f.read_text())
        o = pd.DataFrame(d["outlook"])
        m = pd.DataFrame(d["market"])
        rf = pd.DataFrame(d["realised_fundamentals"])
        x = m.merge(rf.drop(columns=["delivery_end", "realised_available"]), on="delivery_start")
        outl.append(o)
        fund.append(x)
    o = pd.concat(outl).drop_duplicates("delivery_start", keep="last")
    o["delivery_utc"] = pd.to_datetime(o["delivery_start"], utc=True)
    x = pd.concat(fund).drop_duplicates("delivery_start", keep="last")
    x["delivery_utc"] = pd.to_datetime(x["delivery_start"], utc=True)
    x = x[x["realised_available"].astype(bool)]
    return o.set_index("delivery_utc").sort_index(), x.set_index("delivery_utc").sort_index()


def diag_feeds(day: str):
    fc = DIAG / f"forecasts_{day}.json"
    if not fc.exists():
        return None, None, None
    brief = json.loads((DIAG / f"brief_{day}.json").read_text())
    rows = json.loads(fc.read_text())["rows"]
    nt = []
    for k in ("Dm1", "D"):
        nt += json.loads((DIAG / f"notices_{k}_{day}.json").read_text())["rows"]
    return brief, rows, nt


def structural_parts(model: dict, day: pd.DataFrame) -> pd.DataFrame:
    """v2's predicted imbalance per tech (MW) and its c-weighted contribution, as core.predict builds s_struct."""
    I = core.imbalance_features(core.with_da_view(day), [c for c in core.EXTRA_COLS if c in model["I_names"]])
    I = I.reindex(columns=model["I_names"]).to_numpy()
    out = {}
    for k, tech in enumerate(core.TARGETS):
        e = v1.ridge_predict(model["imb"][k], I)
        out[f"ehat_{tech}"] = e * 1000
        out[f"sstr_{tech}"] = model["c"][k + 1] * e
    out["sstr_c0"] = np.full(len(day), model["c"][0])
    return pd.DataFrame(out)


def main() -> None:
    pnl = load_pnl()
    outlook, fund = load_cache()
    hist = v1.history_spreads()
    live_sp = pnl[["delivery_utc", "spread"]]
    spreads = pd.concat([hist, live_sp]).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
    lim = {"max_buy_mw_per_product": 20.0, "max_sell_mw_per_product": 20.0, "max_orders_per_side_per_product": 1,
           "price_floor_eur_mwh": -500.0, "price_cap_eur_mwh": 1200.0}
    t_end = int(core.training_arrays()["t"].max()) + 1

    rows = []
    for day in sorted(pnl["day"].unique()):
        if day < START:
            continue
        products = [str(t) for t in pd.date_range(day, periods=24, freq="h", tz="UTC")]
        gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
        known = spreads[spreads["delivery_utc"] < gate]
        P = pnl[pnl["day"] == day].set_index("delivery_utc")
        res = pd.DataFrame({"delivery_utc": pd.to_datetime(products, utc=True)})
        res["day"] = day
        have_outlook = all(pd.Timestamp(p) in outlook.index for p in products)
        if have_outlook:
            o = outlook.loc[pd.to_datetime(products, utc=True)]
            brief = {"products": products, "order_constraints": lim,
                     "outlook": json.loads(o.reset_index(drop=True).to_json(orient="records"))}
            pred = sv2.predict(brief, known)  # no feeds -> extras False (exact for 01-20..01-28)
            res["s_noext"], res["d_hat"] = pred["s_hat"].to_numpy(), pred["d_hat"].to_numpy()
            dayf = sv2.day_frame(brief, known)
            m = core.fitted(t_end, False, sv2.LAM)
            parts = structural_parts(m, dayf)
            for c in parts:
                res[c + "_noext"] = parts[c].to_numpy()
            dbrief, fc, nt = diag_feeds(day)
            if dbrief is not None:
                dbrief = dict(dbrief, _forecasts=fc, _notices=nt)
                pe = sv2.predict(dbrief, known)
                res["s_ext"] = pe["s_hat"].to_numpy()
                dayf = sv2.day_frame(dbrief, known)
                parts = structural_parts(core.fitted(t_end, True, sv2.LAM), dayf)
                for c in parts:
                    res[c + "_ext"] = parts[c].to_numpy()
        res = res.set_index("delivery_utc").join(P[["side", "sgn", "price", "mw", "filled", "da", "realised", "spread", "pnl"]])
        # Ŝ implied by the logged order: price = d̂ + sgn(|Ŝ| − K·q), q = mw (n = 1, β = 1); q < 20 ⇒ |Ŝ| = 2Kq
        if "d_hat" in res:
            imp = res["sgn"] * ((res["price"] - res["d_hat"]) * res["sgn"] + sv2.K_REAL * res["mw"])
            res["s_implied"] = np.where(res["mw"] < 19.999, res["sgn"] * 2 * sv2.K_REAL * res["mw"], imp)
        rows.append(res.reset_index())
    H = pd.concat(rows, ignore_index=True)

    # fundamentals: actual − DA view (DA_WEIGHTS blend of outlook = latest runs at gate)
    F = fund.join(outlook[[c for c in outlook.columns if "forecaster" in c or c == "thermal_announced_mw"]])
    for tech, act in (("solar", "solar_mw"), ("wind", "wind_mw"), ("load", "demand_mw")):
        F[f"{tech}_da"] = sum(w * F[f"{tech}_{p}"] for w, p in zip(DA_WEIGHTS[tech], PROVIDERS))
        F[f"d_{tech}"] = F[act] - F[f"{tech}_da"]
        for p in PROVIDERS:
            F[f"err_{tech}_{p}"] = F[act] - F[f"{tech}_{p}"]
    F["d_thermal"] = F["thermal_available_mw"] - F["thermal_announced_mw"]
    for t in ("solar", "wind", "load", "thermal"):
        F[f"c_{t}"] = SPREAD_PER_MW[t] * F[f"d_{t}"]
    F["model"] = C0 + F[["c_solar", "c_wind", "c_load", "c_thermal"]].sum(axis=1)
    F["resid"] = F["spread_eur_mwh"] - F["model"]
    keep = ["d_solar", "d_wind", "d_load", "d_thermal", "c_solar", "c_wind", "c_load", "c_thermal", "model", "resid",
            "spread_eur_mwh"] + [c for c in F.columns if c.startswith("err_")]
    H = H.set_index("delivery_utc").join(F[keep]).reset_index()
    H.to_csv(OUT / "days_hourly.csv", index=False)
    F.reset_index().to_csv(OUT / "fund_hourly_all.csv", index=False)

    # ---------- daily table ----------
    def agg(g):
        r = {"pnl": g["pnl"].sum(), "n_buy": int((g["side"] == "buy").sum()), "net_mwh": (g["sgn"] * g["filled"]).sum(),
             "spread": g["spread"].mean()}
        for c in ("s_implied", "s_noext", "s_ext", "c_solar", "c_wind", "c_load", "c_thermal", "model", "resid",
                  "sstr_solar_noext", "sstr_wind_noext", "sstr_load_noext", "sstr_thermal_noext", "sstr_c0_noext",
                  "d_solar", "d_wind", "d_load", "d_thermal", "ehat_wind_noext", "ehat_load_noext",
                  "ehat_thermal_noext", "ehat_solar_noext", "d_hat", "da"):
            if c in g:
                r[c] = g[c].mean()
        r["n_fund"] = int(g["resid"].notna().sum()) if "resid" in g else 0
        return pd.Series(r)

    D = H.groupby("day").apply(agg)
    D.to_csv(OUT / "days_daily.csv")
    pd.set_option("display.width", 250)
    cols = ["pnl", "n_buy", "spread", "s_implied", "s_noext", "s_ext", "model", "resid", "c_solar", "c_wind", "c_load",
            "c_thermal", "n_fund"]
    print(D[[c for c in cols if c in D]].round(1).to_string())
    print("\nstructural forecast parts (no-extras rebuild, EUR/MWh day mean) vs realised contributions")
    print(D[[c for c in D if c.startswith("sstr_")] + ["c_solar", "c_wind", "c_load", "c_thermal"]].round(1).to_string())

    # implied vs rebuilt consistency
    ok = H.dropna(subset=["s_implied", "s_noext"])
    for lab, sub in (("01-20..01-28 (no feeds live)", ok[ok["day"] <= "2025-01-28"]),
                     ("01-29.. (feeds live)", ok[ok["day"] > "2025-01-28"])):
        if len(sub):
            print(f"{lab}: corr(s_implied, s_noext) {np.corrcoef(sub.s_implied, sub.s_noext)[0, 1]:.3f}, "
                  f"median |diff| {np.median(np.abs(sub.s_implied - sub.s_noext)):.2f}, "
                  f"sign agree {np.mean(np.sign(sub.s_implied) == np.sign(sub.s_noext)):.2f}")
    ex = H.dropna(subset=["s_ext"])
    if len(ex):
        print("diag days: median |s_implied − s_ext|", np.median(np.abs(ex.s_implied - ex.s_ext)).round(2),
              "| s_implied − s_noext|", np.median(np.abs(ex.s_implied - ex.s_noext)).round(2))

    # residual stats (all live days with fundamentals, not just since START)
    Fd = F.assign(day=F.index.floor("D")).groupby("day")[["spread_eur_mwh", "model", "resid", "c_solar", "c_wind",
                                                           "c_load", "c_thermal"]].mean()
    Fd = Fd[F.assign(day=F.index.floor("D")).groupby("day").size() >= 20]
    r = Fd["resid"]
    print(f"\nlive day-mean residual ({len(r)} days {r.index.min().date()}..{r.index.max().date()}): mean {r.mean():.2f} "
          f"sd {r.std():.2f} AR1 {r.autocorr(1):.2f}; hourly resid sd {F['resid'].std():.2f}; "
          f"day spread sd {Fd['spread_eur_mwh'].std():.1f}, R2 day {1 - r.var() / Fd['spread_eur_mwh'].var():.2f}")
    for c in ("c_solar", "c_wind", "c_load", "c_thermal", "resid"):
        print(f"  day-mean {c}: mean {Fd[c].mean():6.2f} sd {Fd[c].std():6.2f} AR1 {Fd[c].autocorr(1):5.2f} "
              f"corr w/ spread {np.corrcoef(Fd[c], Fd['spread_eur_mwh'])[0, 1]:.2f}")
    Fd.to_csv(OUT / "fund_daily_all.csv")

    # history comparison: same model on zero-team history, day-level
    hf = core.history_frame()
    hf = hf.dropna(subset=["spread_eur_mwh"])
    hm = C0 + sum(SPREAD_PER_MW[t] * (hf[a] - hf[b]) for t, (a, b) in core.TARGETS.items())
    hr = (hf["spread_eur_mwh"] - hm).groupby(hf.index.floor("D")).mean()
    print(f"history day-mean residual: mean {hr.mean():.2f} sd {hr.std():.2f} AR1 {hr.autocorr(1):.2f}")
    for t, (a, b) in core.TARGETS.items():
        e = (hf[a] - hf[b])
        jf = e[hf.index.month.isin([1, 2])]
        live = F[f"d_{t}"]
        print(f"  {t:8s} actual−DA view MW: history mean {e.mean():7.0f} (Jan–Feb {jf.mean():7.0f}, day-sd "
              f"{e.groupby(e.index.floor('D')).mean().std():6.0f}) | live mean {live.mean():7.0f} "
              f"day-sd {live.groupby(live.index.floor('D')).mean().std():6.0f}")
    for tech in ("solar", "wind", "load"):
        act = core.TARGETS[tech][0]
        hb = {p: (hf[act] - hf[f"{tech}_{p}"]).mean() for p in PROVIDERS}
        lb = {p: F[f"err_{tech}_{p}"].mean() for p in PROVIDERS}
        print(f"  {tech} provider bias hist/live: " + ", ".join(f"{p[-1]} {hb[p]:.0f}/{lb[p]:.0f}" for p in PROVIDERS))


if __name__ == "__main__":
    main()
