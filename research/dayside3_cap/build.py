"""dayside3_cap build: one hourly frame (history 2023-07..2024-12 + live 2025-01..latest) with Ŝ, R_res, cap and the
decoded field (other teams') net DA position. Read-only, no game API.

  nice .venv/bin/python -I research/dayside3_cap/build.py   -> data/dayside3_cap/{hourly,crowd}.parquet

Sources (all on disk):
- history: data/dayside2_diag/hist_hourly.parquet (gate-time Ŝ pieces rebuilt with production code, realised e_k);
  R_res = spread − c0 − Σ c_k·e_k with the frozen end-of-archive structural map c (as research/dayside2_diag/diag.py).
- live Ŝ: traded Ŝ (s_final) recomputed in research/deep_audit/r3_OOS/out/shat_full.parquet (≤ 2026-08-29, equals the
  logged Ŝ), then the bot's logged runs/live/shat_final.jsonl (gate-time Ŝ the live book was built from).
- live spread, R_res, cap: data/krejzac/days (spread_components 'residual' = spread − c0 − Σ c_k·e_k with the same map;
  checked here against the diag rebuild on the overlap).
- field net: decoded team fills from the released DA curves data/orders_decode/curves (research/orders_decode/decode.py
  extract_day), minus our own logged fill = 'crowd' (as research/deep_audit/r3_OOS/build_net.py).
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/orders_decode"))
OUT = ROOT / "data/dayside3_cap"
OUT.mkdir(parents=True, exist_ok=True)
KS = ["solar", "wind", "load", "thermal"]
PIECES = ["P_wind", "P_solar", "P_load", "P_thermal", "P_const", "rest", "ov", "drift", "th"]


def frozen_c() -> np.ndarray:
    from bot import _v2_core as core
    t_end = int(core.training_arrays()["t"].max()) + 1
    return np.asarray(core.fitted(t_end, True, 50.0)["c"], float)


def game_cap(day: str, kcap: float) -> float:
    """Game cap per product. krejzac reports cap 20 for 2025-11-03..11-30, but our own logged book traded 60 MW per
    hour on those days (gross 1331 MWh vs its 480 max), so that label is a dashboard artifact: 20 MW strictly before
    the 2025-07-31 switch, 60 MW after, unless krejzac reports a higher cap (180 MW era)."""
    return kcap if kcap > 60 else (20.0 if day < "2025-07-31" else 60.0)


def krejzac() -> tuple[pd.DataFrame, dict]:
    rows, caps = [], {}
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        if not x.get("complete"):
            continue
        caps[x["day"]] = game_cap(x["day"], float(x["cap_mw"]))
        for h in x["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            rows.append(dict(t=pd.Timestamp(h["delivery_utc"]), spread=h.get("spread_eur_mwh"),
                             real=h.get("realised_price_eur_mwh"), da=h.get("day_ahead_price_eur_mwh"),
                             cap=caps[x["day"]], **{f"kc_{k}": c.get(k) for k in KS + ["residual"]}))
    k = pd.DataFrame(rows).set_index("t")
    k.index = pd.to_datetime(k.index, utc=True)
    return k, caps


def live_shat() -> pd.Series:
    s = pd.read_parquet(ROOT / "research/deep_audit/r3_OOS/out/shat_full.parquet")
    s = pd.Series(s.s_final.to_numpy(), index=pd.to_datetime(s.delivery_utc, utc=True))
    s = s[s.index < pd.Timestamp("2026-08-26", tz="UTC")]  # r3_OOS recompute has no feeds after 08-25 (wrong Ŝ there)
    lg = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(line)
        for p, v in zip(r["products"], r["s_hat"]):
            lg[pd.Timestamp(p).tz_convert("UTC")] = float(v)
    lg = pd.Series(lg).sort_index()
    ov = lg.index.intersection(s.index)
    if len(ov):
        d = (lg[ov] - s[ov]).abs()
        print(f"logged vs recomputed Ŝ overlap {len(ov)} h: max |Δ| {d.max():.3f}, mean {d.mean():.4f}")
    return pd.concat([s, lg[lg.index > s.index.max()]]).sort_index()


def own_fills() -> dict:
    by = {}
    for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl"), str(ROOT / "data/orders_decode/pnl.jsonl")]:
        if not Path(f).exists():
            continue
        for line in open(f):
            r = json.loads(line)
            q = np.zeros(24)
            for o in r.get("hours") or []:
                q[int(o["hour"])] += float(o.get("filled") or 0) * (1 if o["side"] == "buy" else -1)
            by.setdefault(r["day"], q)
    return by


def crowd(caps: dict) -> pd.DataFrame:
    import decode
    own = own_fills()
    rows = []
    for cp in sorted((ROOT / "data/orders_decode/curves").glob("curves_*.json")):
        day = cp.stem.split("_")[1]
        cap = caps.get(day, 20.0 if day < "2025-07-31" else 60.0)
        orders, hrs = decode.extract_day(json.loads(cp.read_text())["products"], cap)
        h = orders.assign(s=np.where(orders.side == "buy", 1, -1) * orders.fill_mw)
        h = h[h.kind != "ambig"]
        agg = h.groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        gb = h[h.s > 0].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        gs = h[h.s < 0].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        q = own.get(day, np.zeros(24))
        for hh in range(24):
            rows.append(dict(t=pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=hh), cap=cap, net=agg[hh],
                             gbuy=gb[hh], gsell=gs[hh], ours=q[hh], crowd=agg[hh] - q[hh], has_own=day in own))
    return pd.DataFrame(rows).set_index("t")


def main():
    c = frozen_c()
    print("frozen c:", np.round(c, 2))
    H = pd.read_parquet(ROOT / "data/dayside2_diag/hist_hourly.parquet")
    hist = pd.DataFrame(index=H.index)
    hist["S"] = H[PIECES].sum(axis=1)
    hist["spread"] = H.spread
    hist["R_res"] = H.spread - c[0] - sum(c[i + 1] * H[f"e_{k}"] for i, k in enumerate(KS))
    hist["cap"] = 0.0
    hist["era"] = "hist"

    kr, caps = krejzac()
    # check krejzac residual vs the diag live rebuild with the same frozen map
    Lh = pd.read_parquet(ROOT / "data/dayside2_diag/live_hourly.parquet")
    rr = Lh.spread - c[0] - sum(c[i + 1] * Lh[f"e_{k}"] for i, k in enumerate(KS))
    j = pd.concat([rr.rename("diag"), kr.kc_residual.rename("kr")], axis=1).dropna()
    print(f"R_res diag vs krejzac: n {len(j)} corr {j.corr().iloc[0, 1]:.4f} mean(kr − diag) {(j.kr - j.diag).mean():+.3f} "
          f"sd {(j.kr - j.diag).std():.3f}")
    off = float((j.kr - j.diag).mean())
    S = live_shat()
    live = pd.DataFrame(index=kr.index)
    live["S"] = S.reindex(kr.index)
    live["spread"] = kr.spread
    live["R_res"] = kr.kc_residual - off  # same level definition as history (spread − c0 − Σ c·e)
    live["cap"] = kr.cap
    live["real"] = kr.real
    live["da"] = kr.da
    live["era"] = np.where(live.cap >= 180, "180", np.where(live.cap >= 60, "60", "20"))
    # diag S (rebuilt v2+ov+drift+th) for a robustness column on the overlap
    live["S_diag"] = Lh[PIECES].fillna(0.0).sum(axis=1).reindex(live.index)
    df = pd.concat([hist, live]).sort_index()
    df["day"] = df.index.floor("D")
    df["hour"] = df.index.hour
    df.to_parquet(OUT / "hourly.parquet")
    print(df.groupby("era").agg(n=("S", "size"), S_ok=("S", "count"), first=("day", "min"), last=("day", "max")))
    if (OUT / "crowd.parquet").exists() and "--crowd" not in sys.argv:
        return
    cr = crowd(caps)
    cr.to_parquet(OUT / "crowd.parquet")
    print("crowd", cr.shape, cr.index.min(), cr.index.max())


if __name__ == "__main__":
    main()
