"""Live re-clear, information only (see README addendum): H13 book from Ŝ_final vs from Ŝ_final − drift, same anchor.
Method = research/sf_r5_nh/prep.py (anchor from the logged passive half, books via strategy_v2rs.ladder, base curve =
released curve minus our logged orders, bot._v2_backtest.clear_book). Realised' = real − K·(net_arm − net_act).
Output out/reclear_nd.csv (hourly), out/reclear_nd.txt."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf_r5_nh"))
from bot._v2_backtest import clear_book  # noqa: E402
from prep import strip, book, anchor  # noqa: E402
KS = (0.0087, 0.02, 0.028)
L = {}
for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
    for line in open(f):
        r = json.loads(line); L[r["round"]] = r
sh = pd.read_parquet(HERE / "out/shat_ext.parquet"); sh["t"] = pd.to_datetime(sh.delivery_utc, utc=True); sh = sh.set_index("t")
H = pd.read_parquet(HERE / "out/hourly.parquet"); real = dict(zip(pd.to_datetime(H.t, utc=True), H.real))
files = {}
for d in [ROOT / "data/orders_decode/curves", ROOT / "data/sf_mayjun/curves", Path("/tmp/sf_r8/curves")]:
    for f in glob.glob(str(d / "curves_*.json")):
        files.setdefault(Path(f).stem.split("_")[1], f)
rec, nolog = [], 0
for day in sorted(files):
    if not ("2025-07-31" <= day <= "2026-07-20"):
        continue
    c = json.load(open(files[day])); lg = L.get(c["days"][0]["source_round_id"])
    if not lg:
        nolog += 1; continue
    byh = {}
    for h in lg["hours"]:
        byh.setdefault(int(h["hour"]), []).append(h)
    weak = 13.0 if day >= "2026-01-26" else 0.0
    for pr in c["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        rows = byh.get(t.hour, [])
        if t.hour < 6 or t not in sh.index or t not in real or len(rows) != 10:
            continue
        s, dr = float(sh.loc[t, "s_final"]), float(sh.loc[t, "drift"])
        if not np.isfinite(s) or s == 0:
            continue
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        p = np.asarray(pr["price_eur_mwh"], float)
        Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
        sg = 1.0 if orders[0][0] == "buy" else -1.0
        d = anchor(orders) - sg * abs(s)
        net_act = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
        r = dict(t=t, day=day, hour=t.hour, real=real[t], net_act=net_act, s=s, drift=dr)
        for name, bk in (("ACT", orders), ("BASE", book(s, d, weak)), ("ND", book(s - dr, d, weak) if s - dr != 0 else [])):
            if bk:
                _, pc, fb = clear_book(p, Sb, Db, bk)
                net = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
            else:
                pc, net = 0.0, 0.0
            r[f"{name}_net"] = net
            for k in KS:
                r[f"{name}@{k}"] = net * (real[t] - k * (net - net_act) - pc)
        rec.append(r)
R = pd.DataFrame(rec); R.to_csv(HERE / "out/reclear_nd.csv", index=False)
out = [f"hours {len(R)}, days {R.day.nunique()} ({R.day.min()}..{R.day.max()}), curve days without logged round {nolog}",
       f"ACT re-clear net vs logged fills: max|Δ| {(R.ACT_net - R.net_act).abs().max():.3f} MW; BASE same side as logged {(np.sign(R.BASE_net.replace(0,np.nan)) == np.sign(R.net_act.replace(0,np.nan))).mean():.3f}",
       f"mean net share/cap: ACT {R.ACT_net.mean()/60:+.3f} BASE {R.BASE_net.mean()/60:+.3f} ND {R.ND_net.mean()/60:+.3f}"]
def stats(D, lab):
    for k in KS:
        x = D[f"ND@{k}"] - D[f"BASE@{k}"]; n = len(x)
        t = x.mean() / (x.std(ddof=1) / np.sqrt(n)) if n > 2 else np.nan
        ex5 = x.sort_values().iloc[:-5].sum()
        mo = x.groupby(x.index.str[:7]).sum()
        out.append(f"{lab} K{k}: n {n} d, BASE {D[f'BASE@{k}'].mean():,.0f}/d, ND−BASE {x.mean():+,.0f}/d t {t:+.2f}, sum {x.sum():+,.0f}, ex-top5 {ex5:+,.0f}, months +{(mo>0).sum()}/−{(mo<0).sum()}")
daily = R.groupby("day")[[c for c in R.columns if "@" in c]].sum()
days = sorted(daily.index)
for lab, d0 in (("all60", days[0]), ("last100", "2026-04-12"), ("last30", "2026-06-21")):
    stats(daily[daily.index >= d0], lab)
k = 0.02; x = (daily[f"ND@{k}"] - daily[f"BASE@{k}"]); out.append("months ND−BASE @0.02: " + ", ".join(f"{m} {v:+,.0f}" for m, v in x.groupby(x.index.str[:7]).sum().items()))
(HERE / "out/reclear_nd.txt").write_text("\n".join(out)); print("\n".join(out))
