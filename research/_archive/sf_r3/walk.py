# sf_r3 copy of sf60_refit2/walk.py: live rows through argv[3], refits/predictions only on 2025-09-01.. eval days.
# Usage: walk.py STEP W END  (END exclusive)
"""Walk-forward refit of the FULL live model (v2 extras -> v2r γ -> Ŝ_v2r) with live 2025 rows appended.

Live rows: per live day, bot/strategy_v2.day_frame on the rebuilt gate brief (outlook + forecasts/notices feeds,
same code path as live) + released outcomes. Training arrays = _v2_core.training_arrays over history ∪ live rows,
truncated to delivery < cutoff; v2r.predict then fits at cutoff = t_end exactly like live.
Refit every STEP days at the block's first gate (D−1 12:00). Live weight w = row repetition.
Usage: walk.py STEP W  -> /tmp/sfrefit2/r3_s{STEP}_w{W}.parquet"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
from bot import _v1_core as v1, _v2_core as core, _v2r_core as cr, strategy_v2 as v2, strategy_v2r as v2r
sys.path.insert(0, str(ROOT / "research/sf60_refit2")); import livedata as ld

STEP, W = int(sys.argv[1]), int(sys.argv[2])
D0, D1 = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp(sys.argv[3], tz="UTC")
EV = pd.Timestamp("2025-09-01", tz="UTC")
DAYS = pd.date_range(D0, D1, freq="D")
DAYS = pd.DatetimeIndex([d for d in DAYS if len(ld.brief(d)["outlook"]) == 24 and "_forecasts" in ld.brief(d)])
EDAYS = DAYS[DAYS >= EV]
hist = core.history_frame()
allsp = pd.concat([v1.history_spreads(), ld.live_spreads()[["delivery_utc", "spread"]]], ignore_index=True)


def live_rows() -> pd.DataFrame:
    _, mk, rf = ld.round_data()
    out = []
    for day in DAYS:
        gate = day - pd.Timedelta(hours=12)
        f = v2.day_frame(ld.brief(day), allsp[allsp.delivery_utc < gate])
        f = f.drop(columns=[c for c in f.columns if c.startswith("recent_")]).set_index("delivery_utc")
        for t in f.index:
            m, r = mk.get(t, {}), rf.get(t, {})
            if m.get("realised_available") and r.get("realised_available"):
                f.loc[t, "spread_eur_mwh"] = m["spread_eur_mwh"]
                f.loc[t, "day_ahead_price_eur_mwh"] = m["day_ahead_price_eur_mwh"]
                f.loc[t, "realised_price_eur_mwh"] = m["settlement_price_eur_mwh"]
                for c in ("solar_mw", "wind_mw", "demand_mw", "thermal_available_mw"):
                    f.loc[t, c] = r[c]
        out.append(f)
    return pd.concat(out)


lv = live_rows()
print("live rows", len(lv), "with outcome", lv.spread_eur_mwh.notna().sum(), "extras nan", lv[list(core.EXTRA_COLS)].isna().any(axis=1).sum())
comb = pd.concat([hist, lv[[c for c in lv.columns if c in hist.columns]]]).sort_index()
comb = comb[~comb.index.duplicated(keep="last")]
core.history_frame.cache_clear(); core.training_arrays.cache_clear()
core.history_frame = lambda: comb  # cr.history_lag/v2.day_frame read it via core.history_frame()
FULL = core.training_arrays.__wrapped__()
is_live = FULL["t"] >= D0.value
print("train rows hist", (~is_live).sum(), "live", is_live.sum())


def set_cutoff(cut_ns: int):
    tr = FULL["t"] < cut_ns
    idx = np.flatnonzero(tr)
    idx = np.concatenate([idx] + [idx[is_live[idx]]] * (W - 1))
    arr = {k: (v[idx] if isinstance(v, np.ndarray) else v) for k, v in FULL.items()}
    core.training_arrays = lambda: arr
    for f in (core.fitted, cr.fitted, cr.history_lag):
        f.cache_clear()


res, fit_s = [], []
for i in range(0, len(EDAYS), STEP or len(EDAYS)):  # STEP 0 = frozen control (history only); eval days only
    block = EDAYS[i:i + (STEP or len(EDAYS))]
    cut = block[0] - pd.Timedelta(hours=12)
    set_cutoff(cut.value if STEP else D0.value)
    t0 = time.time()
    for day in block:
        gate = day - pd.Timedelta(hours=12)
        p = v2r.predict(ld.brief(day), allsp[allsp.delivery_utc < gate])
        if day == block[0]:
            fit_s.append(time.time() - t0)
        if p is not None:
            res.append(p.set_index("delivery_utc").s_hat)
S = pd.concat(res)
print("days", S.index.floor("D").nunique(), "fit s mean/max %.1f/%.1f" % (np.mean(fit_s), np.max(fit_s)))
S.to_frame("s").to_parquet(f"/tmp/sfrefit2/r3_s{STEP}_w{W}.parquet")
