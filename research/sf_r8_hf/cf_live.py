"""Counterfactual on days traded live under q60-hb14: HB14 book (as logged) vs global-bias book, fill at DA proxy."""
import glob, json, sys
import numpy as np, pandas as pd
R = "/home/dev/projects/personal/second-foundation-quant/"
sys.path.insert(0, R)
from bot import strategy_v2rs as rs
dh = {}
for l in open(R + "runs/live/v2rd_dhat.jsonl"):
    try:
        r = json.loads(l); dh[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
    except Exception:
        pass
px = {}
for f in glob.glob(R + "data/krejzac/days/*.json"):
    d = json.load(open(f))
    if not d.get("complete"):
        continue
    for h in d["hours"]:
        if h.get("day_ahead_price_eur_mwh") is None or h.get("realised_price_eur_mwh") is None:
            continue
        px[pd.Timestamp(h["delivery_utc"]).tz_convert("UTC")] = (h["day_ahead_price_eur_mwh"], h["realised_price_eur_mwh"])
act = {json.loads(l)["day"]: json.loads(l)["pnl_eur"] for l in open(R + "runs/live/pnl.jsonl")}
shat = {}
for l in open(R + "runs/live/shat_final.jsonl"):
    r = json.loads(l)
    if r["aligned"] and r["strategy"].endswith("-q60-hb14"):
        shat[r["day"]] = r
res = pd.Series({t: px[t][0] - dh[t] for t in px if t in dh}).sort_index()
rows = []
for day, r in sorted(shat.items()):
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    ok = res[(res.index + pd.Timedelta(hours=1)) <= gate]
    g7 = ok[ok.index >= gate - pd.Timedelta(days=7)]
    g14 = ok[ok.index >= gate - pd.Timedelta(days=14)]
    if len(g7) < 12:
        continue
    b = g7.mean()
    hb = g14.groupby(g14.index.hour).agg(["mean", "size"])
    pnl = {"hb14": 0.0, "base": 0.0}; n = 0; dev = []
    for p, s, d in zip(r["products"], r["s_hat"], r["d_hat"]):
        t = pd.Timestamp(p).tz_convert("UTC")
        if t.hour < 6 or t not in px:
            continue
        da, rl = px[t]; n += 1
        hs = hb.loc[t.hour, "mean"] if t.hour in hb.index and hb.loc[t.hour, "size"] >= 3 else b
        raw = dh.get(t)
        if raw is not None:
            dev.append(d - raw - hs)  # logged shift vs recomputed shift (sanity)
        for name, anchor in (("hb14", d), ("base", d - hs + b)):
            net = sum((v if lim >= da else 0) if sd == "buy" else -(v if lim <= da else 0)
                      for sd, lim, v in rs.ladder(s, anchor, 60.0, 10, -500.0, 4000.0))
            pnl[name] += net * (rl - da)
    if n >= 12:
        rows.append(dict(day=day, hb14=pnl["hb14"], base=pnl["base"], actual=act.get(day),
                         shift_err=float(np.nanmax(np.abs(dev))) if dev else np.nan))
df = pd.DataFrame(rows); df["d"] = df.hb14 - df.base
print(df.round(1).to_string(index=False))
d = df.d
print(f"\nn {len(df)}  hb14 proxy {df.hb14.mean():.0f}/d  base {df.base.mean():.0f}/d  actual {df.actual.mean():.0f}/d  corr(hb14,actual) {df.hb14.corr(df.actual):.2f}")
print(f"HB14 - base: {d.mean():.0f} EUR/day  t {d.mean()/d.std()*np.sqrt(len(d)):.2f}  + {(d>0).sum()}/{len(d)}")
