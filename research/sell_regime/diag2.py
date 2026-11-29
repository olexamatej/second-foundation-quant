"""v2 (data to 2027-12-10/11): (1) re-measure the one-sided sell-day leak on all r3, (2) refresh the persistence
diagnostics with the unseen window 09-15..12-10, (3) flag precision for the frozen grid + S5. Writes flags.parquet.
  .venv/bin/python -I research/sell_regime/diag2.py > research/sell_regime/out_diag2.txt
"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common2 as C

# ---------- (1) leak, krejzac per-team day files (settled days only)
T = []
for f in sorted(glob.glob(str(C.ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    if d["day"] < C.R3 or not d.get("complete") or d.get("settled_hours") != 24:
        continue
    row = dict(day=d["day"], reg=d["regime"], cap=d.get("cap_mw"))
    for t in d["teams"]:
        nm = {"bahnaci.cz": "us", "Els Quantre Fantàstics": "els", "Meow": "meow"}.get(t["team_name"])
        if nm:
            row[nm], row[nm + "_mw"] = t["pnl_eur"], t.get("implied_avg_mw")
    T.append(row)
K = pd.DataFrame(T).set_index("day")
print(f"krejzac r3 days {len(K)}: {K.index.min()}..{K.index.max()}; regimes {K.reg.value_counts().to_dict()}")
K["mo"] = pd.to_datetime(K.index).to_period("M")


def side_right(x, team, sgn):
    return (np.sign(x[team + "_mw"]) == sgn).mean()


print("\n(1) LEAK by window and regime: mean EUR/day (us / Els / Meow), our implied avg MW, side-right share")
W = [("May-Jun 2027", "2027-05-01", "2027-07-01"), ("r3 ..04-04", C.R3, "2027-04-05"), ("04-05..06-30", "2027-04-05", "2027-07-01"),
     ("07-01..09-14", "2027-07-01", C.SEEN_END), ("UNSEEN 09-15..12-11", C.SEEN_END, "9999"), ("R3 all", C.R3, "9999")]
for wl, a, b in W:
    x = K[(K.index >= a) & (K.index < b)]
    for reg, sgn in (("one_sided_sell", -1), ("one_sided_buy", 1), ("mixed", 0)):
        y = x[x.reg == reg]
        if not len(y):
            continue
        sr = "" if not sgn else (f" side-right us {side_right(y, 'us', sgn):.2f} els {side_right(y, 'els', sgn):.2f}"
                                 f" meow {side_right(y, 'meow', sgn):.2f}")
        print(f"  {wl:20s} {reg:15s} n{len(y):3d} us {y.us.mean():+8.0f} els {y.els.mean():+8.0f} meow {y.meow.mean():+8.0f}"
              f" | us avg MW {y.us_mw.mean():+6.1f}{sr}")
print("\n  sell-day leak by month (n, us, els, meow, us avg MW):")
s = K[K.reg == "one_sided_sell"].groupby("mo").agg(n=("us", "size"), us=("us", "mean"), els=("els", "mean"),
                                                   meow=("meow", "mean"), mw=("us_mw", "mean"))
print(s.round(0).to_string())

# ---------- (2) persistence
m = C.hourly(rebuild=True)
D = C.daily(m); F = C.features(D)
print(f"\nhourly frame {m.day.min()}..{m.day.max()}, full days {m.day.nunique()}")
X = pd.concat([D[["sell", "buy", "r", "lab"]], F], axis=1)
X = X[X.sell.notna()]
GR = [("HIST", "2023-01-01", C.R3), ("R3 ..09-14 (v1 saw)", C.R3, C.SEEN_END), ("R3 UNSEEN 09-15..", C.SEEN_END, "9999"),
      ("R3 all", C.R3, "9999")]
print("\n(2) persistence (state at D-2 only is gate-legal)")
for g, a, b in GR:
    x = X[(X.index >= a) & (X.index < b)]
    rr = D.r[(D.index >= a) & (D.index < b)]
    print(f"  {g:22s} n{len(x):4d} P(sell) {x.sell.mean():.2f} | P(sell|sell D-2) {x.sell[x.sell_l2 == 1].mean():.2f}"
          f" | P(sell|nsell3>=1) {x.sell[x.nsell3 >= 1].mean():.2f} | P(sell|nsell3>=2) {x.sell[x.nsell3 >= 2].mean():.2f}"
          f" | P(sell|ms7<0) {x.sell[x.ms7 < 0].mean():.2f} | ac(r) lag1 {rr.autocorr(1):+.2f} lag2 {rr.autocorr(2):+.2f}"
          f" lag7 {rr.autocorr(7):+.2f} | corr(sell,nsell3) {x.sell.corr(x.nsell3):+.2f} corr(r,r7) {x.r.corr(x.r7):+.2f}")

# ---------- (3) flags
G = C.flags(D); G.to_parquet(C.TMP / "flags.parquet")
print("\n(3) flag precision P(sell|sell flag) and P(buy|buy flag) vs base")
for s_ in ("S1", "S2", "S3", "S4", "S5"):
    for g, a, b in GR:
        x = G[(G.index >= a) & (G.index < b) & G.sell.notna()]
        fs, fb = x[f"{s_}_sell"].astype(bool), x[f"{s_}_buy"].astype(bool)
        print(f"  {s_} {g:22s} sellflag {fs.mean():.2f} P(sell|flag) {x.sell[fs].mean():.2f} vs {x.sell.mean():.2f}"
              f" | buyflag {fb.mean():.2f} P(buy|flag) {x.buy[fb].mean():.2f} vs {x.buy.mean():.2f}")
