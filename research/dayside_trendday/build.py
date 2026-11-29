"""Build hourly + daily panels (history 2023-07..2024-12, live 2025-01-10..2026-07-16) with gate-legal day features.
Local files only, no API.  .venv/bin/python -I research/dayside_trendday/build.py
-> data/dayside_trendday/{hourly,daily}.parquet
"""
from __future__ import annotations

import glob, json, sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data/dayside_trendday"
OUT.mkdir(parents=True, exist_ok=True)
HIST = ROOT / "data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
COMP = ("wind", "solar", "load", "thermal", "residual")


def hist_hourly() -> pd.DataFrame:
    from bot import features as bf
    h = pd.read_parquet(ROOT / "research/overlay/hist_shat.parquet").set_index("delivery_utc")
    gf = bf.gate_frame(HIST)[["wind_rev", "solar_rev", "load_rev", "returning_outage_mw"]]
    h = h.join(gf).rename(columns={"s_hat": "shat", "returning_outage_mw": "retout"})
    h["src"] = "hist"
    return h[(h.index >= "2023-06-20") & (h.index < "2025-01-01")]


def live_hourly() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        j = json.loads(Path(f).read_text())
        if not j.get("complete") or len(j["hours"]) != 24:
            continue
        for r in j["hours"]:
            c = r.get("spread_components_eur_mwh") or {}
            rows.append({"delivery_utc": pd.Timestamp(r["delivery_utc"]), "da": r["day_ahead_price_eur_mwh"],
                         "spread": r["spread_eur_mwh"], "our_net": r["our_net_mwh"], "our_pnl": r["our_pnl_eur"],
                         "cap": j["cap_mw"], "regime": j["regime"], **{f"c_{k}": c.get(k, np.nan) for k in COMP}})
    k = pd.DataFrame(rows).set_index("delivery_utc").sort_index()
    F = pd.concat([pd.read_parquet(ROOT / "data/sf_mayjun/feats25.parquet"), pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")])
    F = F[~F.index.duplicated(keep="last")][["on", "th", "wind_rev", "solar_rev", "load_rev", "retout"]].rename(columns={"on": "shat"})
    k = k.join(F)
    k["src"] = "live"
    return k


def daily(h: pd.DataFrame) -> pd.DataFrame:
    h = h.copy()
    h["day"] = h.index.floor("D")
    h["e"] = h.spread - h.shat
    g = h.groupby("day")
    d = pd.DataFrame({"n": g.spread.count(), "S": g.spread.sum(), "A": g.spread.apply(lambda x: x.abs().sum()),
                      "smean": g.spread.mean(), "r": g.e.mean(), "nshat": g.shat.count(),
                      "shm": g.shat.mean(), "sagree": g.shat.apply(lambda x: abs(np.sign(x).mean())),
                      "wrev": g.wind_rev.mean(), "srev": g.solar_rev.mean(), "lrev": g.load_rev.mean(),
                      "retout": g.retout.mean(), "da_mean": g.da.mean(), "src": g.src.first()})
    d["T"] = d.S.abs() / d.A
    d["trend"] = (d["T"] >= 0.6).astype(int)
    d["dir"] = np.sign(d.S)
    # D-1 morning (hours 00..10) — gate-legal for D: product end <= 11:00 D-1 < gate 12:00 D-1
    mor = h[h.index.hour <= 10]
    for col, name in (("e", "em010"), ("spread", "m010")):
        m = mor.groupby("day")[col].agg(["mean", "count"])
        m = m[m["count"] == 11]["mean"]
        d[name] = m.reindex(d.index - pd.Timedelta(days=1)).to_numpy()
    last_end = mor.index.max()  # sanity: features for D use rows with delivery_utc + 1h <= D - 12h
    for D in d.index:
        used = mor[(mor.index >= D - pd.Timedelta(days=1)) & (mor.index < D)]
        if len(used):
            assert (used.index + pd.Timedelta(hours=1)).max() <= D - pd.Timedelta(hours=12), D
    da = d.da_mean
    d["dda"] = (da.shift(1) - da.shift(2).rolling(7, min_periods=5).mean()).where(
        d.index.to_series().diff().dt.days.eq(1))  # DA(D-1) known at gate (cleared at D-2 gate)
    d["wkend"] = (d.index.dayofweek >= 5).astype(int)
    # is D-1 really the previous calendar day? (dda/em010 index-based)
    return d


def main():
    H = pd.concat([hist_hourly(), live_hourly()]).sort_index()
    H = H[~H.index.duplicated(keep="last")]
    H.to_parquet(OUT / "hourly.parquet")
    D = pd.concat([daily(H[H.src == "hist"]), daily(H[H.src == "live"])])
    D = D[(D.n == 24)]
    D.to_parquet(OUT / "daily.parquet")
    for s in ("hist", "live"):
        x = D[D.src == s]
        print(s, len(x), x.index.min().date(), x.index.max().date(), "with shat", int((x.nshat == 24).sum()),
              "trend share", round(x.trend.mean(), 3), "feat nan:", x[["em010", "wrev", "retout", "dda"]].isna().sum().to_dict())


if __name__ == "__main__":
    main()
