"""Live re-clear of the per-hour-bias arms vs rebuilt live H13 book (BASE). Method = research/sf_r8_sb/reclear_nd.py.
Inputs: sf_r8_sb out frames (/tmp copy), runs/live/v2rd_dhat.jsonl, released curves, logged rounds.
Output out/reclear_live.csv (hourly), out/reclear_live.txt."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf_r5_nh")); sys.path.insert(0, str(HERE))
from bot._v2_backtest import clear_book  # noqa: E402
from prep import strip, book, anchor  # noqa: E402
from common import biases, shifts, ARMS, KS, stats, blk  # noqa: E402
SB = Path("/tmp/sf_r8/main_copy_sf_r8_sb/out")
L = {}
for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
    for line in open(f):
        r = json.loads(line); L[r["round"]] = r
sh = pd.read_parquet(SB / "shat_ext.parquet"); sh["t"] = pd.to_datetime(sh.delivery_utc, utc=True); sh = sh.set_index("t")
H = pd.read_parquet(SB / "hourly.parquet"); H["t"] = pd.to_datetime(H.t, utc=True)
real = dict(zip(H.t, H.real)); da = H.set_index("t").da
dh = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True); dh["t"] = pd.to_datetime(dh.delivery_utc, utc=True)
dh = dh.drop_duplicates("t", keep="last").set_index("t").d_hat
R_ = (da - dh.reindex(da.index)).dropna()
files = {}
for d in [ROOT / "data/orders_decode/curves", ROOT / "data/sf_mayjun/curves", Path("/tmp/sf_r8/curves")]:
    for f in glob.glob(str(d / "curves_*.json")):
        files.setdefault(Path(f).stem.split("_")[1], f)
days = [d for d in sorted(files) if "2025-11-01" <= d <= "2026-07-20"]
BI = biases(R_, days)
rec, skip = [], dict(nolog=0, nodhat=0, anchor_mismatch=0)
for day in days:
    c = json.load(open(files[day])); lg = L.get(c["days"][0]["source_round_id"])
    if not lg:
        skip["nolog"] += 1; continue
    byh = {}
    for h in lg["hours"]:
        byh.setdefault(int(h["hour"]), []).append(h)
    B = BI[day]
    for pr in c["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        rows = byh.get(t.hour, [])
        if t.hour < 6 or t not in sh.index or t not in real or len(rows) != 10:
            continue
        s = float(sh.loc[t, "s_final"])
        if not np.isfinite(s) or s == 0:
            continue
        orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
        p = np.asarray(pr["price_eur_mwh"], float)
        Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
        sg = 1.0 if orders[0][0] == "buy" else -1.0
        d = anchor(orders) - sg * abs(s)
        net_act = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
        dhat = dh.get(t, np.nan)
        ok = np.isfinite(dhat) and np.isfinite(B["g7"]) and abs(d - dhat - B["g7"]) < 1.0
        if not np.isfinite(dhat):
            skip["nodhat"] += 1
        elif not ok:
            skip["anchor_mismatch"] += 1
        sgn = 1.0 if s > 0 else -1.0
        sft = shifts(B, t.hour, sgn) if ok else {a: 0.0 for a in ARMS}
        r = dict(t=t, day=day, hour=t.hour, blk=blk(t.hour), sgn=sgn, real=real[t], da_log=float(rows[0]["da"]), net_act=net_act,
                 s=s, used=ok, anc_err=(d - dhat - B["g7"]) if np.isfinite(dhat) else np.nan, **{f"sh_{a}": v for a, v in sft.items()})
        for name, sh_ in [("ACT", None), ("BASE", 0.0)] + [(a, sft[a]) for a in ARMS]:
            bk = orders if sh_ is None else book(s, d + sh_, 13.0)
            _, pc, fb = clear_book(p, Sb, Db, bk)
            net = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
            q = sum(o[2] for o in bk)
            r[f"{name}_net"] = net; r[f"{name}_q"] = q; r[f"{name}_pc"] = pc
            for k in KS:
                r[f"{name}@{k}"] = net * (real[t] - k * (net - net_act) - pc)
        rec.append(r)
R = pd.DataFrame(rec); R.to_csv(HERE / "out/reclear_live.csv", index=False)
U = R[R.used]
out = [f"hours {len(R)} (used {len(U)}), days {R.day.nunique()} ({R.day.min()}..{R.day.max()}), skips {skip}",
       f"ACT re-clear vs logged fills max|Δ| {(R.ACT_net - R.net_act).abs().max():.3f} MW; anchor − (D̂+g7) median |err| {R.anc_err.abs().median():.3f}",
       "mean shift €/MWh on used hours: " + ", ".join(f"{a} {U[f'sh_{a}'].mean():+.2f} (|.| {U[f'sh_{a}'].abs().mean():.1f})" for a in ARMS)]
# fill rates (filled/q) by block × side
fr = []
for nm in ("BASE",) + ARMS:
    g = U.assign(fill=U[f"{nm}_net"].abs()).groupby(["blk", "sgn"]).apply(lambda x: x.fill.sum() / x[f"{nm}_q"].sum(), include_groups=False)
    fr.append(g.rename(nm))
out.append("fill rate filled/ordered by block(0..4=00-05,06-09,10-15,16-19,20-23) × side(+1 buy):\n" + pd.concat(fr, axis=1).round(2).to_string())
daily = R.groupby("day")[[c for c in R.columns if "@" in c]].sum()
dd = sorted(daily.index); mid = dd[len(dd) // 2]
for lab, D in (("all", daily), (f"H1 <{mid}", daily[daily.index < mid]), (f"H2 ≥{mid}", daily[daily.index >= mid])):
    for a in ARMS:
        for k in KS:
            st = stats(D, a, k)
            out.append(f"{lab:14s} {a:6s} K{k}: n {st['n']} BASE {st['base']:,.0f}/d Δ {st['d']:+,.0f}/d t {st['t']:+.2f} ex5 {st['ex5']:+,.0f} months +{st['mp']}/−{st['mm']}")
for a in ARMS:
    x = daily[f"{a}@0.02"] - daily["BASE@0.02"]
    out.append(f"months {a} @0.02: " + ", ".join(f"{m} {v:+,.0f}" for m, v in x.groupby(x.index.str[:7]).sum().items()))
    hb = (U[f"{a}@0.02"] - U["BASE@0.02"]).groupby([U.blk, U.sgn]).sum() / R.day.nunique()
    out.append(f"by block×side {a} @0.02 €/day: " + ", ".join(f"b{b}{'B' if s > 0 else 'S'} {v:+.0f}" for (b, s), v in hb.items()))
(HERE / "out/reclear_live.txt").write_text("\n".join(out)); print("\n".join(out))
