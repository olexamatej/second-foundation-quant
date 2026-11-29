"""HB14 out-of-sample proxy on game days after the R8-HF window (07-21..), fill at observed DA (harness rule)."""
import glob, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, "/home/dev/projects/personal/second-foundation-quant")
from bot import strategy_v2rs as rs
R = "/home/dev/projects/personal/second-foundation-quant/"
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
act = {}
for l in open(R + "runs/live/pnl.jsonl"):
    r = json.loads(l)
    act[r["day"]] = r["pnl_eur"]
shat = {}
for l in open(R + "runs/live/shat_final.jsonl"):
    r = json.loads(l)
    if r["aligned"] and "-hb" not in r["strategy"]:  # hb rows already carry the hourly shift in d_hat
        shat[r["day"]] = r  # last row per day wins
res = pd.Series({t: px[t][0] - dh[t] for t in px if t in dh}).sort_index()
rows = []
for day, r in sorted(shat.items()):
    if day < "2026-07-21":
        continue
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    ok = res[(res.index + pd.Timedelta(hours=1)) <= gate]
    g7 = ok[ok.index >= gate - pd.Timedelta(days=7)]
    g14 = ok[ok.index >= gate - pd.Timedelta(days=14)]
    if len(g7) < 12:
        continue
    b = g7.mean()
    hb = g14.groupby(g14.index.hour).agg(["mean", "size"])
    cap = min(float(r["cap_buy"]), 60.0)
    pnl = {"base": 0.0, "hb14": 0.0}; n = 0
    for p, s, d in zip(r["products"], r["s_hat"], r["d_hat"]):
        t = pd.Timestamp(p).tz_convert("UTC")
        if t.hour < 6 or t not in px:
            continue
        da, rl = px[t]; n += 1
        hs = hb.loc[t.hour, "mean"] if t.hour in hb.index and hb.loc[t.hour, "size"] >= 3 else b
        for name, anchor in (("base", d), ("hb14", d - b + hs)):
            net = sum((v if lim >= da else 0) if sd == "buy" else -(v if lim <= da else 0)
                      for sd, lim, v in rs.ladder(s, anchor, cap, 10, -500.0, 4000.0))
            pnl[name] += net * (rl - da)
    if n >= 12:
        rows.append(dict(day=day, hours=n, base=pnl["base"], hb14=pnl["hb14"], actual=act.get(day)))
df = pd.DataFrame(rows); df["d"] = df.hb14 - df.base
print(df.round(0).to_string(index=False))
d = df.d
print(f"\nn {len(df)} days {df.day.min()}..{df.day.max()}  base proxy {df.base.mean():.0f}/d  actual {df.actual.mean():.0f}/d  corr(base proxy, actual) {df.base.corr(df.actual):.2f}")
print(f"HB14 - base: {d.mean():.0f} EUR/day  t {d.mean()/d.std()*np.sqrt(len(d)):.2f}  days + {(d>0).sum()}/{len(d)}  ex-top-5 {d.sort_values().iloc[:-5].sum():.0f}")
