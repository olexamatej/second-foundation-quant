"""Live paired re-clear + proxy, lag1 OFF (bot path: Ŝ_v2 = v2r.predict s_v2, drift on its OWN store as the VM nolag1
book did, + thermal) and wind_anom k in {0.5,1,1.5}, vs base = s_final (live config, data/shat_full.parquet).
Re-clear = sf_r3_sh/evalc.py method (strip our logged orders from the released curve, d̂ from the logged ladder,
rebuild H13 ladder for base and arm). Also WS = trailing wind-error sensitivity arm (gate-legal, see README).
-> out/live_reclear.csv, out/live_proxy.csv, out/live_arms.parquet"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf_r2_tl"))
from bot._v2_backtest import clear_book
from bot import _v2rb_core as cb
from live_reclear import ladder, strip
K0 = 0.0195
OUT = Path(__file__).resolve().parent / "out"
d = pd.read_parquet(ROOT / "data/shat_full.parquet").set_index("delivery_utc")
spdf = d.spread.dropna().rename("spread").rename_axis("delivery_utc").reset_index()


def drift(S):
    sh = {x: (cb.shift(spdf, S, x, 0.5, 10.0, 5, 15.0) or 0.0) for x in sorted(S.index.floor("D").unique())}
    return pd.Series(S.index.floor("D").map(sh).to_numpy(), index=S.index)


d["drift_on_re"] = drift(d.s_v2r); d["drift_off"] = drift(d.s_v2)
d["on_re"] = d.s_v2r + d.drift_on_re + d.thermal
d["off"] = d.s_v2 + d.drift_off + d.thermal
d["off_ondrift"] = d.s_v2 + d.drift + d.thermal          # sh's proxy definition
H = pd.read_parquet(ROOT / "data/live_forecasts/hist_feat.parquet"); Lf = pd.read_parquet(ROOT / "data/live_forecasts/live_feat.parquet")
Lf.index = pd.to_datetime(Lf.index, utc=True)
d["wa"] = (Lf.wind_anom.astype(float) / H.wind_anom.astype(float).std()).reindex(d.index).fillna(0.0)
# wind-error sensitivity: realised wind − gate wind forecast (GW); known for hours ending <= gate (D-1 11:00)
rf = {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    for x in json.load(open(f))["realised_fundamentals"]:
        if x.get("realised_available"): rf[pd.Timestamp(x["delivery_start"]).tz_convert("UTC")] = x["wind_mw"]
d["werr"] = (pd.Series(rf).reindex(d.index) - Lf.wind_lvl.reindex(d.index)) / 1000
d["resid"] = d.spread - d.s_final
# trailing 30-day slope of resid on werr, using hours < gate (D-1 12:00 -> delivery < D-1 11:00 end), per day
days = sorted(d.index.floor("D").unique()); beta = {}
for D in days:
    w = d[(d.index < D - pd.Timedelta(hours=13)) & (d.index >= D - pd.Timedelta(days=31))].dropna(subset=["werr", "resid"])
    beta[D] = np.polyfit(w.werr, w.resid, 1)[0] if len(w) > 200 else np.nan
d["beta_w"] = d.index.floor("D").map(beta)
# WS arm: scale wind_anom by trailing |beta| relative to its long-run mean -4.5 (k=1 at beta=-4.5), clipped to [0, 2.5]
d["kws"] = np.clip(d.beta_w / -4.5, 0, 2.5).fillna(1.0)
ARMS = {"on_re": d.on_re, "off": d.off, "off_ondrift": d.off_ondrift}
for k in (0.5, 1.0, 1.5):
    ARMS[f"wa{k}"] = d.s_final + k * d.wa; ARMS[f"off+wa{k}"] = d.off + k * d.wa
ARMS["ws"] = d.s_final + d.kws * d.wa; ARMS["off+ws"] = d.off + d.kws * d.wa
for k, v in ARMS.items(): d["v_" + k] = v
d.to_parquet(OUT / "live_arms.parquet")
q = lambda s: np.clip(s / (2 * K0), -60, 60)
ok = d.spread.notna(); P = pd.DataFrame({"day": d.day}); P["base"] = q(d.s_final) * d.spread
for k in ARMS: P[k] = q(d["v_" + k]) * d.spread
P[ok].to_csv(OUT / "live_proxy.csv")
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
        p = np.asarray(pr['price_eur_mwh'], float); S = np.asarray(pr['cumulative_supply_mw'], float); Dm = np.asarray(pr['cumulative_demand_mw'], float)
        Sb, Db = strip(p, S, Dm, orders); real = obs[0]['realised']
        _, pa, fa = clear_book(p, Sb, Db, orders); na = sum(f if o[0] == 'buy' else -f for o, f in zip(orders, fa))
        rec = dict(t=t, day=str(t.date()), h=t.hour, cap=cap, s=s, spread=real - obs[0]['da'], pnl_log=sum(o['pnl'] for o in obs), pnl_act=na * (real - pa))
        for k in ["base"] + list(ARMS):
            sv = s if k == "base" else float(d.at[t, "v_" + k]); bk = ladder(sv, dh, cap)
            if bk:
                _, pb, fb = clear_book(p, Sb, Db, bk); net = sum(f if o[0] == 'buy' else -f for o, f in zip(bk, fb))
            else: pb, net = pa, 0.0
            rec[k] = net * (real - pb); rec[k + "|kr"] = net * ((real - K0 * (net - na)) - pb)
        rows.append(rec)
R = pd.DataFrame(rows); R.to_csv(OUT / "live_reclear.csv", index=False)
print(miss, "days", R.day.nunique(), R.day.min(), R.day.max(), "corr act/log", round(R[["pnl_act", "pnl_log"]].corr().iloc[0, 1], 4), round(R.pnl_act.sum()), round(R.pnl_log.sum()))
m = d.index >= "2025-03-01"
print("on_re vs s_final corr", np.corrcoef(d.on_re[m], d.s_final[m])[0, 1].round(5), "MAD", (d.on_re - d.s_final)[m].abs().mean().round(3), "drift corr", np.corrcoef(d.drift_on_re[m], d.drift[m])[0, 1].round(4))
