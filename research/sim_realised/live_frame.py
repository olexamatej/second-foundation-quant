"""Live hourly frame from dashboard JSON cache (I/O edge): DA, realised, team net, realised fundamentals vs DA view, Ŝ.

  uv run python -I research/sim_realised/live_frame.py /tmp/sr      # cache dir with live_*.json, w_*.json, v2rb_shat.jsonl
Cache fetched read-only from GET api/market/range, api/weather (dashboard) and runs/live/v2rb_shat.jsonl (sf-vm).
"""
from __future__ import annotations
import glob, json, sys
from pathlib import Path
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"


def market_rows(paths):
    rows = []
    for p in paths:
        for d in json.load(open(p))["days"]:
            for r in d["rows"]:
                tr = r.get("team_result") or {}
                rows.append({"delivery_utc": r["delivery_utc"], "da": r.get("day_ahead_price_eur_mwh"),
                             "real": r.get("realised_price_eur_mwh"), "sp": r.get("spread_eur_mwh"),
                             "vol": r.get("day_ahead_volume_mw"), "net": tr.get("net_energy_mwh"),
                             "pnl": tr.get("pnl_eur"), "strategy": tr.get("strategy")})
    return pd.DataFrame(rows)


def weather_rows(paths):
    rows = []
    for p in paths:
        for h in json.load(open(p))["hours"]:
            r = {"delivery_utc": h["delivery_utc"]}
            for t in ("wind", "solar", "load"):
                r[f"{t}_da"] = h[t]["da_view"]; r[f"{t}_real"] = h[t]["realised"]
            r["th_ann"] = h["thermal"]["announced"]; r["th_real"] = h["thermal"]["available"]
            rows.append(r)
    return pd.DataFrame(rows)


def build(cache: Path) -> pd.DataFrame:
    m = market_rows(sorted(glob.glob(str(cache / "live_*.json"))))
    w = weather_rows(sorted(glob.glob(str(cache / "w_*.json"))))
    s = pd.read_json(cache / "v2rb_shat.jsonl", lines=True)
    for x in (m, w, s):
        x["delivery_utc"] = pd.to_datetime(x["delivery_utc"], utc=True)
    m, w = m.drop_duplicates("delivery_utc", keep="last"), w.drop_duplicates("delivery_utc", keep="last")
    s = s.drop_duplicates("delivery_utc", keep="last")
    f = m.merge(w, on="delivery_utc", how="left").merge(s, on="delivery_utc", how="left")
    f = f.dropna(subset=["sp", "wind_real"]).sort_values("delivery_utc", ignore_index=True)
    f["dS"] = f.solar_real - f.solar_da; f["dW"] = f.wind_real - f.wind_da
    f["dL"] = f.load_real - f.load_da; f["dT"] = f.th_real - f.th_ann
    return f


if __name__ == "__main__":
    f = build(Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sr"))
    OUT.mkdir(exist_ok=True); f.to_parquet(OUT / "live_h.parquet")
    print(f.shape, f.delivery_utc.min(), f.delivery_utc.max(), "s_hat coverage", f.s_hat.notna().mean().round(3),
          "net coverage", f.net.notna().mean().round(3))
