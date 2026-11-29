"""Paired live evaluation of Ŝ candidates on the recomputed traded Ŝ (data/shat_full.parquet, s_final).
RECLEAR: per hour with a logged book, strip our orders from the released DA curve, recover d̂ from the logged
ladder (A before 2026-01-26, H13 after), rebuild the H13 ladder on s_final and on the variant, re-clear both
(kr 0 and 0.0195). PROXY: q = clip(Ŝ/2K0, ±60)·spread on every hour with Ŝ (incl. 10-15..11-08 recompute-only).
Output out/hourly_reclear.csv, out/hourly_proxy.csv."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf_r2_tl"))
from bot._v2_backtest import clear_book
from live_reclear import ladder, strip
K0 = 0.0195
OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)
d = pd.read_parquet(ROOT / "data/shat_full.parquet").set_index("delivery_utc")
H = pd.read_parquet(ROOT / "data/live_forecasts/hist_feat.parquet"); Lf = pd.read_parquet(ROOT / "data/live_forecasts/live_feat.parquet")
Lf.index = pd.to_datetime(Lf.index, utc=True)
for f in ("res_dod", "wind_anom"):
    d["z_" + f] = (Lf[f].astype(float) / H[f].astype(float).std()).reindex(d.index).fillna(0.0)
# m010 = mean spread D-1 00-10 UTC (gate-known)
sp = d.spread.dropna(); sp = sp[sp.index.hour <= 10]; m = sp.groupby(sp.index.floor("D")).mean()
d["m010"] = (d.index.floor("D") - pd.Timedelta(days=1)).map(m).fillna(0.0) if True else 0
h = d.index.hour
V = {"tilt3": lambda s: s + 3, "tilt1.5": lambda s: s + 1.5,
     "rs3": lambda s: s + np.where(h >= 17, 3.0, np.where((h >= 10) & (h <= 16), -3.0, 0.0)),
     "resdod-1": lambda s: s - d.z_res_dod.to_numpy(), "resdod-2": lambda s: s - 2 * d.z_res_dod.to_numpy(),
     "windanom+1": lambda s: s + d.z_wind_anom.to_numpy(), "m010_0.1": lambda s: s + 0.1 * d.m010.to_numpy()}
for k, f in V.items():
    d["v_" + k] = f(d.s_final.to_numpy())
d.to_parquet(OUT / "variants.parquet")
# proxy
P = pd.DataFrame({"day": d.day})
q = lambda s: np.clip(s / (2 * K0), -60, 60)
ok = d.spread.notna()
P["base"] = q(d.s_final) * d.spread
for k in V: P[k] = q(d["v_" + k]) * d.spread
P[ok].to_csv(OUT / "hourly_proxy.csv")
# reclear
L = {}
for f in ['/tmp/sfm/pnl.jsonl', str(ROOT / 'runs/live/pnl.jsonl')]:
    for line in open(f):
        r = json.loads(line)
        if not r.get('voided_by'): L[r['round']] = r
files = {}
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_202*.json")) + sorted(glob.glob("/tmp/tl/curves/curves_202*.json"))):
    files[Path(f).name] = f
rows, miss = [], {"nolog": 0, "noS": 0, "side": 0, "shape": 0, "ok": 0}
for name in sorted(files):
    c = json.load(open(files[name])); di = c['days'][0]; lg = L.get(di['source_round_id'])
    if not lg: miss["nolog"] += 1; continue
    byh = {}
    for x in lg['hours']: byh.setdefault(int(x['hour']), []).append(x)
    cap = 60.0 if max((sum(x['mw'] for x in v) for v in byh.values()), default=0) > 20.5 else 20.0
    if cap < 60: continue
    for pr in c['products']:
        t = pd.Timestamp(pr['delivery_start']).tz_convert("UTC"); obs = byh.get(t.hour, [])
        if t not in d.index or not obs: miss["noS"] += 1; continue
        s = float(d.at[t, "s_final"]); orders = [(o['side'], float(o['price']), float(o['mw'])) for o in obs]
        if (orders[0][0] == 'buy') != (s > 0): miss["side"] += 1; continue
        dh = None
        for wk in ((13.0, 0.0) if t >= pd.Timestamp("2026-01-26", tz="UTC") else (0.0, 13.0)):
            b0 = ladder(s, 0.0, cap, weak=wk)
            if len(b0) != len(orders): continue
            dd = np.array(sorted(o[1] for o in orders)) - np.array(sorted(o[1] for o in b0))
            if np.ptp(dd) <= 0.05: dh = float(np.median(dd)); break
        if dh is None: miss["shape"] += 1; continue
        miss["ok"] += 1
        p = np.asarray(pr['price_eur_mwh'], float); S = np.asarray(pr['cumulative_supply_mw'], float); D = np.asarray(pr['cumulative_demand_mw'], float)
        Sb, Db = strip(p, S, D, orders); real = obs[0]['realised']
        _, pa, fa = clear_book(p, Sb, Db, orders); na = sum(f if o[0] == 'buy' else -f for o, f in zip(orders, fa))
        rec = dict(t=t, day=str(t.date()), h=t.hour, s=s, spread=real - obs[0]['da'], pnl_log=sum(o['pnl'] for o in obs), pnl_act=na * (real - pa))
        for k in ["base"] + list(V):
            sv = s if k == "base" else float(d.at[t, "v_" + k]); bk = ladder(sv, dh, cap)
            if bk:
                _, pb, fb = clear_book(p, Sb, Db, bk); net = sum(f if o[0] == 'buy' else -f for o, f in zip(bk, fb))
            else: pb, net = pa, 0.0
            rec[k] = net * (real - pb); rec[k + "|kr"] = net * ((real - K0 * (net - na)) - pb); rec[k + "|net"] = net
        rows.append(rec)
R = pd.DataFrame(rows); R.to_csv(OUT / "hourly_reclear.csv", index=False)
print(miss, "days", R.day.nunique(), R.day.min(), R.day.max(), "corr act/log", round(R[["pnl_act", "pnl_log"]].corr().iloc[0, 1], 4), round(R.pnl_act.sum()), round(R.pnl_log.sum()))
