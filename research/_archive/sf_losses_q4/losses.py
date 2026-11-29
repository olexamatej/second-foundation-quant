"""Decompose live PnL 2025-08-02..10-27 (game days). Usage: python3 losses.py /tmp/sfl"""
import json, sys, collections as C
import pandas as pd, numpy as np
D = sys.argv[1]
rows = [json.loads(l) for l in open(f"{D}/pnl.jsonl")]
last = {}
for r in rows: last[r["day"]] = r            # last revision per day wins
H = []
for day, r in last.items():
    by = C.defaultdict(list)
    for h in r["hours"]: by[(h["hour"], h["side"])].append(h)
    for (hr, side), hs in by.items():
        hs = sorted(hs, key=lambda h: h["price"] if side == "sell" else -h["price"])  # most aggressive first
        n = len(hs)
        for i, h in enumerate(hs):
            H.append(dict(day=day, strat=r["strategy"], hour=int(hr), side=side, rung=i, nr=n,
                          half="agg" if (n >= 2 and i < n // 2) else ("passive" if n >= 2 else "single"),
                          price=h["price"], mw=h["mw"], filled=h["filled"], da=h["da"], realised=h["realised"], pnl=h["pnl"]))
h = pd.DataFrame(H); h["day"] = pd.to_datetime(h["day"])
dash = json.load(open(f"{D}/teams.json"))["daily"]
dd = pd.DataFrame(dash)[["day", "regime", "dominant_driver", "cap_mw", "our_pnl_eur", "our_day_rank", "best_team_name", "wrong_side_hours", "wrong_side_cost_eur"]]
dd["day"] = pd.to_datetime(dd["day"])
sh = {}
for l in open(f"{D}/v2rb_shat.jsonl"):
    r = json.loads(l); sh[r["delivery_utc"]] = r["s_hat"]
s = pd.Series(sh); s.index = pd.to_datetime(s.index, utc=True)
# map game hour -> delivery hour: test UTC vs Europe/Prague local by side-sign agreement
def attach(tz):
    if tz == "UTC":
        ts = pd.to_datetime(h["day"]).dt.tz_localize("UTC") + pd.to_timedelta(h["hour"], "h")
    else:
        ts = (pd.to_datetime(h["day"]) + pd.to_timedelta(h["hour"], "h")).dt.tz_localize(tz, ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
    return ts.map(s)
W = h[(h.day >= "2025-08-02") & (h.day <= "2025-10-27")].copy()
best = None
for tz in ["UTC", "Europe/Prague"]:
    v = attach(tz).loc[W.index]
    m = v.notna()
    agree = ((v[m] > 0) == (W.side[m] == "buy")).mean()
    print(f"tz {tz}: Ŝ coverage {m.mean():.2f}, sign(Ŝ base)==side {agree:.3f}")
    if best is None or agree > best[1]: best = (tz, agree, v)
W["s"] = best[2]; print("using", best[0])
W["abs_s"] = W.s.abs()
W["base_side"] = np.where(W.s > 0, "buy", np.where(W.s < 0, "sell", None))
W["flip"] = W.base_side.notna() & (W.base_side != W.side)
W["wkend"] = W.day.dt.dayofweek >= 5
W = W.merge(dd, on="day", how="left")
W["dow"] = W.day.dt.day_name().str[:3]
W["month"] = W.day.dt.strftime("%m")
W["seg"] = np.where(W.day < "2025-09-04", "A 08-02..09-03", "B 09-04..10-27")
pd.set_option("display.width", 200); pd.set_option("display.max_rows", 200)
k = lambda x: round(x / 1e3, 1)
def tab(by, df=W):
    g = df.groupby(by).agg(kEUR=("pnl", "sum"), MWh=("filled", "sum"), days=("day", "nunique"))
    g["kEUR"] = g.kEUR.map(k); g["EUR/MWh"] = (df.groupby(by).pnl.sum() / g.MWh).round(2)
    return g
print("\n== total by segment"); print(tab("seg"))
print("\n== strategy config (game-day order)")
g = W.groupby("strat").agg(first=("day", "min"), last=("day", "max"), days=("day", "nunique"), kEUR=("pnl", "sum"))
g["kEUR"] = g.kEUR.map(k); g["k/day"] = (g.kEUR / g.days).round(2); print(g.sort_values("first"))
for by in [["seg", "side"], ["seg", "half"], ["seg", "wkend"], ["seg", "regime"], ["seg", "dominant_driver"], ["seg", "month"]]:
    print("\n== by", by); print(tab(by))
W["hblk"] = pd.cut(W.hour, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"])
print("\n== hour block x seg"); print(tab(["seg", "hblk"]).unstack(0)["kEUR"])
print("\n== hour x seg (kEUR)"); print(tab(["hour", "seg"]).kEUR.unstack())
W["sb"] = pd.cut(W.abs_s, [-.01, 6, 13, 25, 1e9], labels=["<6", "6-13", "13-25", ">25"])
print("\n== |Ŝ| bucket"); print(tab(["seg", "sb"]))
print("\n== agg-only hours (DA between halves) vs both"); 
hh = W.groupby(["day", "hour", "side"]).apply(lambda x: pd.Series(dict(af=x[x.half == "agg"].filled.sum() > 0, pf=x[x.half == "passive"].filled.sum() > 0, pnl=x.pnl.sum(), seg=x.seg.iloc[0])))
hh["fill"] = np.where(hh.af & ~hh.pf, "agg_only", np.where(hh.af & hh.pf, "both", "none/passive"))
print((hh.groupby(["seg", "fill"]).pnl.sum() / 1e3).round(1).unstack())
print("\n== overlay sign flip vs raw base Ŝ (counterfactual: flipped hours, base ≈ −actual)")
f = W.groupby(["strat", "flip"]).pnl.sum().map(k).unstack(); f["cf_gain_if_base_k"] = (-2 * f.get(True, 0)).round(1)
f["flip_share_MWh"] = (W[W.flip].groupby("strat").filled.sum() / W.groupby("strat").filled.sum()).round(3); print(f)
print("\n== daily, worst 10")
d = W.groupby("day").agg(strat=("strat", "first"), pnl=("pnl", "sum"), net=("filled", lambda x: 0), regime=("regime", "first"), drv=("dominant_driver", "first"),
                         rank=("our_day_rank", "first"), best=("best_team_name", "first"), wsh=("wrong_side_hours", "first"), wsc=("wrong_side_cost_eur", "first"))
sell = W[W.side == "sell"].groupby("day").filled.sum(); buy = W[W.side == "buy"].groupby("day").filled.sum()
d["netMWh"] = buy.reindex(d.index, fill_value=0) - sell.reindex(d.index, fill_value=0)
d["flipMWh"] = W[W.flip].groupby("day").filled.sum().reindex(d.index, fill_value=0)
d["mean_s"] = W.groupby("day").s.mean().round(1)
d["dow"] = d.index.day_name().str[:3]
w = d.sort_values("pnl").head(10); w["pnl"] = w.pnl.map(k); print(w.drop(columns="net"))
print("worst10 sum k", w.pnl.sum(), "| all-days sum k", k(d.pnl.sum()))
print("\n== all days B segment"); b = d[d.index >= "2025-09-04"].copy(); b["pnl"] = b.pnl.map(k); print(b.drop(columns="net").to_string())
W.to_csv("/tmp/sfl/hours_q4.csv", index=False)
