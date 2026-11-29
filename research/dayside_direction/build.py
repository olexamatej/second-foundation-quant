"""dayside_direction step 1: day-level gate features + target, history and live, one feature function for both.

  nice .venv/bin/python -I research/dayside_direction/build.py  -> data/dayside_direction/days.parquet
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from bot import backtest as bk  # noqa: E402

OUT = ROOT / "data/dayside_direction"
OUT.mkdir(parents=True, exist_ok=True)
H0, H1 = 6, 23
TECH = ("load", "wind", "solar")


def gate_of(day: pd.Timestamp) -> pd.Timestamp:
    return day - pd.Timedelta(hours=12)


def fc_day(fc: pd.DataFrame, day: pd.Timestamp) -> dict:
    """fc: forecast rows whose value_date is in D. Gate vintage = latest issue ≤ G per (tech, forecaster),
    early vintage = earliest issue. Returns hourly consensus netload for both + provider dispersion."""
    G = gate_of(day)
    fc = fc[fc.create_date_utc <= G]
    assert len(fc) and fc.create_date_utc.max() <= G
    fc = fc.assign(h=fc.value_date_utc.dt.hour)
    out = {}
    for tag, pick in (("gate", "max"), ("early", "min")):
        sel = fc.create_date_utc == fc.groupby(["technology", "forecaster"]).create_date_utc.transform(pick)
        hp = fc[sel].groupby(["technology", "forecaster", "h"]).value_mw.mean().unstack("h")  # (tech,prov) x 24
        if hp.shape[1] < 24:
            return {}
        cons = {t: hp.loc[t].mean(axis=0).to_numpy() for t in TECH if t in hp.index.get_level_values(0)}
        if len(cons) < 3:
            return {}
        out[tag] = cons["load"] - cons["wind"] - cons["solar"]
        if tag == "gate":
            provs = sorted(set(hp.index.get_level_values(1)))
            nl_p = [hp.loc[("load", p)].to_numpy() - hp.loc[("wind", p)].to_numpy() - hp.loc[("solar", p)].to_numpy()
                    for p in provs if all((t, p) in hp.index for t in TECH)]
            out["disp"] = float(np.std([x[H0:H1 + 1].mean() for x in nl_p])) if len(nl_p) >= 2 else np.nan
    return out


def notice_mw(nt: pd.DataFrame, day: pd.Timestamp, G: pd.Timestamp) -> float:
    """Mean unavailable MW over hours 06–23 of D from notices known at G (latest version per event)."""
    nt = nt[nt.published_utc <= G]
    if not len(nt):
        return 0.0
    assert nt.published_utc.max() <= G
    nt = nt.sort_values("version").drop_duplicates("event_id", keep="last")
    hrs = pd.date_range(day + pd.Timedelta(hours=H0), periods=H1 - H0 + 1, freq="h")
    tot = np.zeros(len(hrs))
    s, e, mw = nt.start_utc.to_numpy(), nt.end_utc.to_numpy(), nt.unavailable_mw.to_numpy()
    for i, t in enumerate(hrs.to_numpy()):
        tot[i] = mw[(s < t + np.timedelta64(1, "h")) & (e > t)].sum()
    return float(tot.mean())


def feats_for(day, fc, nt) -> dict:
    f = fc_day(fc, day)
    if not f:
        return {}
    g, e = f["gate"], f["early"]
    sl = slice(H0, H1 + 1)
    return dict(nl=g[sl].mean() / 1e3, nlr=(g[sl].mean() - e[sl].mean()) / 1e3,
                ramp=(g[17:22].mean() - g[10:16].mean()) / 1e3, disp=f["disp"] / 1e3,
                th=notice_mw(nt, day, gate_of(day)) / 1e3)


# ---------------- history ----------------
def history_rows():
    A = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(A)[["delivery_utc", "da", "spread"]]
    nt = pd.concat([pd.read_parquet(f) for f in sorted(A.glob("thermal_notices/*.parquet"))], ignore_index=True)
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").set_index("delivery_utc").s_hat
    rows = []
    for m in sorted(A.glob("forecasts/*.parquet")):
        fc = pd.read_parquet(m)
        fc["vday"] = fc.value_date_utc.dt.normalize()
        for day, g in fc.groupby("vday"):
            if day < pd.Timestamp("2023-05-01", tz="UTC"):
                continue
            r = feats_for(day, g, nt)
            if r:
                rows.append(dict(day=day, **r))
    F = pd.DataFrame(rows).set_index("day")
    px["day"] = px.delivery_utc.dt.normalize()
    px["h"] = px.delivery_utc.dt.hour
    px["s_hat"] = px.delivery_utc.map(rec)
    return F, px


# ---------------- live ----------------
def live_rows():
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        for h in x["hours"]:
            da, re = h.get("day_ahead_price_eur_mwh"), h.get("realised_price_eur_mwh")
            rows.append(dict(delivery_utc=pd.Timestamp(h["delivery_utc"]), da=da, our=h.get("our_net_mwh"),
                             spread=(re - da) if (re is not None and da is not None) else np.nan, cap=x.get("cap_mw")))
    px = pd.DataFrame(rows)
    px["day"] = px.delivery_utc.dt.normalize()
    px["h"] = px.delivery_utc.dt.hour
    # naive Ŝ: sf_shadow feats on + th (+ day drift from the Panel would be a day constant; use logged v2rb store as fallback)
    S = pd.concat([pd.read_parquet(ROOT / "data/sf_mayjun/feats25.parquet"), pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")])
    S = S[~S.index.duplicated(keep="last")]
    px["s_hat"] = px.delivery_utc.map(S.on + S.th)
    feeds = sorted(glob.glob("/tmp/sfrefit2/feeds_*.json"))
    out = []
    for p in feeds:
        day = pd.Timestamp(Path(p).stem.split("_")[1], tz="UTC")
        d = json.loads(Path(p).read_text())
        fc = pd.DataFrame(d["fc"])
        if not len(fc):
            continue
        fc["create_date_utc"] = pd.to_datetime(fc.create_date_utc, utc=True)
        fc["value_date_utc"] = pd.to_datetime(fc.value_date_utc, utc=True)
        fc = fc[fc.value_date_utc.dt.normalize() == day]
        nt = pd.DataFrame(d["nt"])
        if len(nt):
            for c in ("published_utc", "start_utc", "end_utc"):
                nt[c] = pd.to_datetime(nt[c], utc=True)
        else:
            nt = pd.DataFrame(columns=["event_id", "version", "published_utc", "start_utc", "end_utc", "unavailable_mw"])
        r = feats_for(day, fc, nt)
        if r:
            out.append(dict(day=day, **r))
    return pd.DataFrame(out).set_index("day"), px


def day_table(F: pd.DataFrame, px: pd.DataFrame, period: str) -> pd.DataFrame:
    w = px[(px.h >= H0) & (px.h <= H1)]
    g = w.groupby("day")
    d = pd.DataFrame({"y": g.spread.mean(), "nsp": g.spread.count(), "da": g.da.mean(),
                      "shm": g.s_hat.mean(), "nsh": g.s_hat.count()}).asfreq("D")
    d = d.join(F, how="left")
    # anomalies vs D−28..D−1 (each day's own gate vintage; values for D−k are all known at D's gate since their gates are earlier)
    d["nla"] = d.nl - d.nl.shift(1).rolling(28, min_periods=14).mean()
    d["tha"] = d.th - d.th.shift(1).rolling(28, min_periods=14).mean()
    # DA(D−1) is cleared at D−2's gate; DA(D) is unknown at D's gate → shift ≥ 1
    d["daf"] = d.da.shift(1) - d.da.shift(2).rolling(27, min_periods=10).mean()
    d["wkend"] = (d.index.day_of_week >= 5).astype(float)
    d["period"] = period
    return d


def main():
    Fh, ph = history_rows()
    Fl, pl = live_rows()
    dh = day_table(Fh, ph, "hist").loc["2023-07-01":"2024-12-31"]
    dl = day_table(Fl, pl, "live").loc["2025-01-10":"2026-07-16"]
    D = pd.concat([dh, dl])
    D.to_parquet(OUT / "days.parquet")
    keep = ["delivery_utc", "day", "h", "spread", "s_hat", "our"]
    H = pd.concat([ph.assign(our=np.nan)[keep].assign(period="hist"), pl[keep].assign(period="live")], ignore_index=True)
    H.to_parquet(OUT / "hours.parquet")
    print(D.groupby("period")[["y", "shm", "nla", "nlr", "ramp", "tha", "daf", "disp"]].describe().T.to_string())


if __name__ == "__main__":
    main()
