"""Day-level gate-legal uncertainty U1 (provider disagreement on residual load, r1) and U2 (|r1 - r17| revision of the
DA_WEIGHTS-blend residual load), hours 06-23 UTC, plus thermal notice count (descriptive). Live from
data/live_forecasts/<day>.json (rows already filtered to create <= gate), history from data/history/*/forecasts.
Run: .venv/bin/python -I research/sf_r6_un/feats.py   -> out/u_live.parquet, out/u_hist.parquet"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot.features import DA_WEIGHTS, PROVIDERS
OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)


def day_u(fc: pd.DataFrame) -> pd.DataFrame:
    fc = fc.copy()
    for c in ("create_date_utc", "value_date_utc"):
        fc[c] = pd.to_datetime(fc[c], utc=True)
    fc["t"] = fc.value_date_utc.dt.floor("h")
    day = fc.t.dt.floor("D"); gate = day - pd.Timedelta(hours=12)
    fc = fc[fc.create_date_utc <= gate]
    fc["lead"] = ((gate - fc.create_date_utc).dt.total_seconds() // 3600).astype(int)
    fc = fc[fc.lead.isin([1, 17]) & (fc.t.dt.hour >= 6)]
    g = fc.groupby(["t", "lead", "forecaster", "technology"]).value_mw.mean().unstack("technology")
    g["res"] = g["load"] - g["wind"] - g["solar"]
    r = g["res"].unstack("forecaster")  # index (t, lead), cols providers
    r1 = r.xs(1, level="lead")
    u1h = r1[list(PROVIDERS)].std(axis=1, ddof=1)
    # DA blend per tech, then residual
    bl = {}
    for lead in (1, 17):
        x = g.xs(lead, level="lead")
        tot = 0
        for tech in ("load", "wind", "solar"):
            w = pd.Series(DA_WEIGHTS[tech], index=list(PROVIDERS))
            v = x[tech].unstack("forecaster")[list(PROVIDERS)]
            b = (v * w).sum(axis=1) / w.sum()
            tot = tot + (b if tech == "load" else -b)
        bl[lead] = tot
    u2h = (bl[1] - bl[17].reindex(bl[1].index)).abs()
    h = pd.DataFrame({"u1h": u1h, "u2h": u2h})
    h["day"] = h.index.floor("D")
    return h


def main():
    # live
    rows, nts = [], {}
    for p in sorted((ROOT / "data/live_forecasts").glob("20*.json")):
        j = json.loads(p.read_text())
        rows += j["forecasts"]
        d = pd.Timestamp(j["day"], tz="UTC")
        # notices published <= gate overlapping the delivery day
        n = 0
        for x in j["notices"]:
            if pd.Timestamp(x["start_utc"]) < d + pd.Timedelta(days=1) and pd.Timestamp(x["end_utc"]) > d:
                n += 1
        nts[d] = n
    hl = day_u(pd.DataFrame(rows))
    hl.to_parquet(OUT / "uh_live.parquet")
    dl = hl.groupby("day")[["u1h", "u2h"]].mean().rename(columns={"u1h": "U1", "u2h": "U2"})
    dl["NT"] = pd.Series(nts)
    dl.to_parquet(OUT / "u_live.parquet"); print("live", dl.shape, dl.index.min(), dl.index.max()); print(dl.describe())
    fs = sorted(glob.glob(str(ROOT / "data/history/*/forecasts/*.parquet")))
    hh = day_u(pd.concat([pd.read_parquet(x) for x in fs]))
    hh.to_parquet(OUT / "uh_hist.parquet")
    dh = hh.groupby("day")[["u1h", "u2h"]].mean().rename(columns={"u1h": "U1", "u2h": "U2"})
    dh.to_parquet(OUT / "u_hist.parquet"); print("hist", dh.shape, dh.index.min(), dh.index.max()); print(dh.describe())


if __name__ == "__main__":
    main()
