"""March flip: decompose Ŝ (v2 / lag-1 overlay / drift shift) on replayable live days and replay Ŝ variants.
Read-only; no API.

Ŝ_v2r per hour: seed research/drift_fix/shat_v2r_live.parquet (01-01..02-12, extras-free) + live store
runs/live/v2rb_shat.jsonl (03-15+, what the live bot recorded before the shift). D̂: seed + runs/live/v2rd_dhat.jsonl.
Overlay γ0 + γ1·recent_y12 recomputed (cutoff = t_end for every live day, so γ is constant); Ŝ_v2 = Ŝ_v2r − overlay.
Book: v2.ladder off plain D̂ (no_dhat), n = 1 at 20 MW, 10 at 60/180; fills/impact as research/sizing/live_replay_late.py.

  nice -n 19 .venv/bin/python research/why_live/march_flip/live.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from research.drift_fix.live_replay import LIVE, all_spreads, gate_spreads, live_rounds  # noqa: E402
from variants import VARIANTS, shift  # noqa: E402

KREAL, KDA = 0.0195, 0.0087
OUT = Path(__file__).parent / "out"


def series(df, col="s_hat"):
    df = df.copy()
    df["t"] = pd.to_datetime(df["delivery_utc"], utc=True)
    return df.drop_duplicates("t", keep="last").set_index("t")[col].astype(float)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rounds = live_rounds()
    lh = pd.read_csv(LIVE)
    lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    sp = all_spreads(rounds, lh)
    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    live_s = series(pd.read_json(ROOT / "runs/live/v2rb_shat.jsonl", lines=True))
    S = pd.concat([series(seed), live_s])
    S = S[~S.index.duplicated(keep="last")].sort_index()
    D = pd.concat([series(seed, "d_hat"), series(pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True), "d_hat")])
    D = D[~D.index.duplicated(keep="last")]
    t_end = int(core.training_arrays()["t"].max()) + 1
    gam = {ex: core_r.fitted(t_end, ex, v2.LAM)["gamma"] for ex in (False, True)}
    print("gamma extras=False", gam[False].round(4), " extras=True", gam[True].round(4))
    # overlay per hour of S (extras-free for the seed, feeds for 03-15+)
    days = pd.DatetimeIndex(sorted(S.index.floor("D").unique()))
    ov = {}
    for day in days:
        lag = core_r.lag1_features(gate_spreads(sp, day), pd.Series([day]))["recent_y12"].iloc[0]
        g = gam[day >= pd.Timestamp("2025-03-01", tz="UTC")]
        ov[day] = (float(g[0] + g[1] * lag) if np.isfinite(lag) else np.nan, lag)
    OV = pd.Series({t: ov[t.floor("D")][0] for t in S.index})
    stores = {"v2r": S, "v2": (S - OV).dropna()}
    dec, rows = [], []
    for d, r in rounds.items():
        day = pd.Timestamp(d, tz="UTC")
        H = pd.DataFrame(r["hours"])
        if "realised" not in H or len(H) < 20:
            continue
        H["t"] = pd.to_datetime(d + " " + H["hour"] + ":00", utc=True)
        H = H[H["t"].isin(S.index) & H["t"].isin(D.index) & H["realised"].notna() & H["da"].notna()]
        if len(H) < 20 or not np.isfinite(ov[day][0]):
            continue
        gs = gate_spreads(sp, day)
        sh = {v: shift(gs, stores[b], day, k, hl, cap, am) for v, (b, k, hl, cap, am) in VARIANTS.items()}
        s_v2r = S.loc[H["t"]].to_numpy()
        spread = (H["realised"] - H["da"]).to_numpy()
        dec.append({"day": d, "n": len(H), "spread": spread.mean(), "S_v2r": s_v2r.mean(), "overlay": ov[day][0],
                    "y12": ov[day][1], "S_v2": s_v2r.mean() - ov[day][0], "shift_live": sh["a_live"],
                    "shift_v2": sh["b_v2_shift"], "shift_am": sh["d_am"], "live_pnl": r["pnl_eur"]})
        for h, s0, dh in zip(H.itertuples(), s_v2r, D.loc[H["t"]].to_numpy()):
            own = (h.filled or 0.0) * (1.0 if h.side == "buy" else -1.0)
            real0, da0 = h.realised + KREAL * own, h.da - KDA * own
            for v, (b, *_r) in VARIANTS.items():
                s = (s0 if b == "v2r" else s0 - ov[day][0]) + sh[v]
                for L in (20.0, 60.0, 180.0):
                    ob = v2.ladder(s, dh, L, 1 if L == 20.0 else 10, -500.0, 4000.0)
                    net = 0.0
                    for side, lim, vol in ob:  # most aggressive first (ladder order)
                        sg = 1.0 if side == "buy" else -1.0
                        dap = da0 + KDA * (net + sg * vol)
                        if (lim >= dap) if sg > 0 else (lim <= dap):
                            net += sg * vol
                        else:
                            break
                    rows.append({"day": d, "hour": h.t.hour, "variant": v, "limit": L, "s": s,
                                 "spread": h.realised - h.da, "net": net,
                                 "pnl": net * (real0 - KREAL * net - (da0 + KDA * net))})
    X = pd.DataFrame(dec)
    X["S_live"] = X["S_v2r"] + X["shift_live"]
    X.to_csv(OUT / "decomp_daily.csv", index=False)
    pd.set_option("display.width", 220)
    print(X.round(1).to_string(index=False))
    for name, m in (("Jan", X.day < "2025-02"), ("Feb", (X.day >= "2025-02") & (X.day < "2025-03")),
                    ("Mar", X.day >= "2025-03")):
        x = X[m]
        print(f"{name} n={len(x)} mean spread {x.spread.mean():6.1f}  S_v2 {x.S_v2.mean():6.1f}  overlay {x.overlay.mean():6.1f}"
              f"  shift {x.shift_live.mean():5.1f}  resid(post) {(x.spread - x.S_live).mean():6.1f} | corr spread~ "
              f"S_v2 {x.spread.corr(x.S_v2):.2f} overlay {x.spread.corr(x.overlay):.2f} y12 {x.spread.corr(x.y12):.2f}"
              f" S_v2r {x.spread.corr(x.S_v2r):.2f} S_live {x.spread.corr(x.S_live):.2f}")
    R = pd.DataFrame(rows)
    R.to_parquet(OUT / "live_hourly.parquet")
    Dd = R.groupby(["variant", "limit", "day"])["pnl"].sum().unstack(["variant"])
    res = []
    for L in (20.0, 60.0, 180.0):
        P = Dd.loc[L]
        for name, m in (("all", P.index >= ""), ("JanFeb", P.index < "2025-03"), ("Mar", P.index >= "2025-03")):
            p = P[m]
            for v in VARIANTS:
                dd = p[v] - p["a_live"]
                t = dd.mean() / dd.std() * np.sqrt(len(dd)) if dd.std() > 0 else 0.0
                res.append({"limit": L, "win": name, "variant": v, "n": len(p), "total_k": p[v].sum() / 1e3,
                            "vs_a_k": dd.sum() / 1e3, "t": t, "better%": (dd > 0).mean() * 100})
    Rs = pd.DataFrame(res)
    Rs.to_csv(OUT / "live_summary.csv", index=False)
    print(Rs.pivot_table(index="variant", columns=["limit", "win"], values="vs_a_k").round(0).to_string())
    print(Rs.pivot_table(index="variant", columns=["limit", "win"], values="t").round(2).to_string())
    print(Rs[Rs.variant == "a_live"].pivot_table(index="variant", columns=["limit", "win"], values="total_k").round(0).to_string())


if __name__ == "__main__":
    main()
