"""Tidy VM-only dataset -> data/lead180_runaway/{teams_day,hours,forecasts,shat}.parquet. Run after fetch_vm.py."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "data/lead180_runaway"

T, H = [], []
for fn in sorted(glob.glob(str(OUT / "vm_days/*.json"))):
    d = json.load(open(fn))
    if not d.get("complete") or len(d.get("hours") or []) != 24:
        continue
    for t in d["teams"]:
        T.append(dict(day=d["day"], team=t["team_name"], team_id=t["team_id"], pnl=t["pnl_eur"], implied_mw=t.get("implied_avg_mw"),
                      rank=t.get("day_rank"), overall_rank=t.get("overall_rank"), is_us=bool(t.get("is_us")),
                      style=t.get("inferred_style"), cluster_size=t.get("cluster_size"), cap=d.get("cap_mw"), regime=d.get("regime")))
    for x in d["hours"]:
        c = x.get("spread_components_eur_mwh") or {}
        H.append(dict(day=d["day"], hour=x["hour_utc"], da=x["day_ahead_price_eur_mwh"], realised=x["realised_price_eur_mwh"],
                      spread=x["spread_eur_mwh"], **{f"c_{k}": c.get(k) for k in ("wind", "solar", "load", "thermal", "residual")},
                      our_net=x.get("our_net_mwh"), our_pnl=x.get("our_pnl_eur"), dominant_driver=x.get("dominant_driver")))
T = pd.DataFrame(T); H = pd.DataFrame(H)
T["day"] = pd.to_datetime(T.day); H["day"] = pd.to_datetime(H.day)
# implied MW = PnL / sum_h spread_h (flat-equivalent MW, as lead180_reverse); VM implied_avg_mw is often null
ss = H.groupby("day").spread.sum().rename("sum_spread"); T = T.join(ss, on="day")
T["implied_mw_calc"] = T.pnl / T.sum_spread
T.to_parquet(OUT / "teams_day.parquet"); H.to_parquet(OUT / "hours.parquet")

v = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(str(OUT / "vm_r3_*.csv")))], ignore_index=True)
v["t"] = pd.to_datetime(v.delivery_utc, utc=True); v = v.drop_duplicates("t", keep="last").sort_values("t")
v.to_parquet(OUT / "r3_analysis_raw.parquet")
F = []
for k in ("wind", "solar", "load"):
    P = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in v[f"forecasts.{k}.forecasters_mw"]], float)
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in v[f"forecasts.{k}.da_weights"]], float)
    base = dict(day=v.t.dt.tz_localize(None).dt.normalize().values, hour=v.t.dt.hour.values, variable=k,
                da_view=v[f"forecasts.{k}.da_view_mw"].values, actual=v[f"forecasts.{k}.realised_mw"].values,
                spread_per_mw=v[f"forecasts.{k}.spread_per_mw_eur"].values, mae_mw=v.get(f"forecaster_mae_mw.{k}", pd.Series(np.nan, index=v.index)).values)
    for i in range(P.shape[1]):
        F.append(pd.DataFrame({**base, "provider": i + 1, "forecast": P[:, i], "da_weight": W[:, i]}))
th = dict(day=v.t.dt.tz_localize(None).dt.normalize().values, hour=v.t.dt.hour.values, variable="thermal", provider=0,
          forecast=v["forecasts.thermal.announced_mw"].values, da_view=v["forecasts.thermal.announced_mw"].values,
          actual=v["forecasts.thermal.available_mw"].values, spread_per_mw=v["forecasts.thermal.spread_per_mw_eur"].values)
F.append(pd.DataFrame(th))
F = pd.concat(F, ignore_index=True); F.to_parquet(OUT / "forecasts.parquet")

S = []
for l in open(ROOT / "runs/live/shat_final.jsonl"):
    r = json.loads(l)
    for p, s, dh in zip(r["products"], r["s_hat"], r.get("d_hat") or [None] * len(r["s_hat"])):
        S.append(dict(day=pd.Timestamp(r["day"]), hour=pd.Timestamp(p).hour, s_hat_post_tilt=s, d_hat=dh, strategy=r["strategy"], cap=r["cap_buy"], logged_utc=r["utc"]))
S = pd.DataFrame(S).drop_duplicates(["day", "hour"], keep="last"); S.to_parquet(OUT / "shat.parquet")

for n, x in [("teams_day", T), ("hours", H), ("forecasts", F), ("shat", S), ("r3_analysis_raw", v.assign(day=v.t))]:
    print(n, len(x), x.day.min(), x.day.max())
print("teams/day", T.groupby("day").size().describe()[["min", "max"]].tolist(), "hours/day", H.groupby("day").size().unique())
print("implied_mw null share", T.implied_mw.isna().mean().round(3), "| max |pnl - sum q*s| us:",
      (H.groupby("day").apply(lambda g: (g.our_net * g.spread).sum()) - T[T.is_us].set_index("day").pnl).abs().max())
T["m"] = T.day.dt.to_period("M")
sel = T[T.team.isin(["Els Quantre Fantàstics", "Meow"]) | T.is_us].assign(team=lambda d: np.where(d.is_us, "us (bahnaci.cz)", d.team))
print(sel.pivot_table(index="m", columns="team", values="pnl", aggfunc="mean").round(0))
print(sel.pivot_table(index="m", columns="team", values="implied_mw_calc", aggfunc="mean").round(1))
