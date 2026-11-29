"""Live replay of the hour-block variants on settled live rounds (engine = research/decide_drift/part4: Ŝ_v2r and
D̂ from the seed + live stores, v2rd bias, live fill model with own-impact removed, K_DA / K_REAL).
Ŝ_v2 = Ŝ_v2r − ov_daily, with the frozen live γ (extras fit from 2025-03-01, as research/aggr/h3/live.py).
Variant pre-shift stores: Ŝ_v2r + w_ov·(ov_block − ov_daily) on every stored hour.
  .venv/bin/python research/hour_block/live.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / "research/decide_drift"))

from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rs as v2rs  # noqa: E402
from part2_live_and_starvation import K_DA, K_REAL, load_live_data, replay_live_book  # noqa: E402
import hb  # noqa: E402

CFGS = [(20.0, 1, v2.ladder), (60.0, 10, v2rs.ladder), (180.0, 10, v2rs.ladder)]
EXTRAS_FROM = pd.Timestamp("2025-03-01", tz="UTC")


def main() -> None:
    rounds, sp, _, _, all_s, _, _, all_d = load_live_data()
    t_end = int(core.training_arrays()["t"].max()) + 1
    gd = {e: core_r.fitted(t_end, e, v2.LAM)["gamma"] for e in (False, True)}
    gb = {e: hb.block_gamma(t_end, e, v2.LAM) for e in (False, True)}
    print("gamma daily", {e: np.round(g, 3).tolist() for e, g in gd.items()})
    print("gamma block", {e: {b: np.round(g, 3).tolist() for b, g in G.items()} for e, G in gb.items()})

    # per-hour overlays for every stored hour (y12 is gate-known: D−1 00–11)
    idx = all_s.index
    days = idx.floor("D")
    y = core_r.lag1_features(sp, pd.Series(days.unique()))
    y12 = y.set_index("delivery_utc")["recent_y12"].reindex(idx).to_numpy(float)
    ex = np.asarray(days >= EXTRAS_FROM)
    hrs = idx.hour.to_numpy()
    ov_d = np.where(ex, gd[True][0] + gd[True][1] * y12, gd[False][0] + gd[False][1] * y12)
    ov_b = np.where(ex, hb.ov_block(gb[True], hrs, y12), hb.ov_block(gb[False], hrs, y12))
    dov = pd.Series(np.nan_to_num(ov_b - ov_d), index=idx)  # NaN y12 -> v2r store unchanged
    stores = {v: all_s + wo * dov for v, (wo, _) in hb.VARIANTS.items()}

    dhat = dict(zip(all_d.index, all_d.to_numpy(float)))
    sp_da = sp.dropna(subset=["da"])[["delivery_utc", "da"]]
    rows = []
    for d, r in sorted(rounds.items()):
        H = pd.DataFrame(r["hours"])
        if len(H) < 20 or "realised" not in H:
            continue
        H["t"] = pd.to_datetime(d + " " + H["hour"].astype(str).str.zfill(2) + ":00", utc=True)
        H = H[H["t"].isin(all_s.index) & H["t"].isin(all_d.index) & H["realised"].notna() & H["da"].notna()]
        if len(H) < 20:
            continue
        D = pd.Timestamp(d, tz="UTC")
        gate = D - pd.Timedelta(hours=12)
        gs = sp[sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        b, nb = v2rd.bias(sp_da, gate, dhat)
        b_eff = float(b) if (nb >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS) else 0.0
        hours = H["t"].dt.hour.to_numpy()
        S = {}
        for v, (wo, wd) in hb.VARIANTS.items():
            pre = stores[v].loc[H["t"]].to_numpy(float)
            S[v] = hb.final_shat(pre, hours, gs, stores[v], D, wd)
        dh = all_d.loc[H["t"]].to_numpy(float)
        for i, h in enumerate(H.itertuples(index=False)):
            own = float(h.filled or 0.0) * (1.0 if h.side == "buy" else -1.0)
            real0, da0 = float(h.realised) + K_REAL * own, float(h.da) - K_DA * own
            for v in hb.VARIANTS:
                for L, n, fn in CFGS:
                    pnl, net = replay_live_book(S[v][i], dh[i] + b_eff, L, n, fn, da0, real0, use_kda=True)
                    rows.append({"variant": v, "day": d, "hour": int(hours[i]), "mw": L, "net": net, "pnl": pnl,
                                 "spread": float(h.realised) - float(h.da), "s": S[v][i]})
    R = pd.DataFrame(rows)
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    R.to_parquet(out / "live.parquet")
    print(R["day"].nunique(), "live days", R["day"].min(), "..", R["day"].max())


if __name__ == "__main__":
    main()
