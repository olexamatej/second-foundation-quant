"""Live replay of the curve-shape remap on recorded live Ŝ (runs/live/v2rb_shat.jsonl), D̂ (v2rd_dhat.jsonl).

Coefficients frozen from history (fit on all 2023-07..2024-12 walk-forward Ŝ, gate-known before live). mv uses the live
D-2 same-hour curve (research/live_impact/cache/curves_<day>.json, includes team orders) shifted by the change in the
DA blend / announced thermal (dashboard api/weather da_view). Settlement as research/thermal_feeds/live.py: own impact
removed (realised + 0.0195·own, DA − 0.0087·own), then ladder filled vs DA0 + 0.0087·net, realised − 0.028·net.

  uv run python -I research/sim_realised/live_replay.py /tmp/sr
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing")); sys.path.insert(0, str(HERE))
from evaluate import sizer  # noqa: E402  research/sizing/evaluate.py
import curve_term as ct  # noqa: E402

KREAL, KDA, KOWN = 0.028, 0.0087, 0.0195
CURVES = ROOT / "research/live_impact/cache"


def frozen_coefs(m: pd.DataFrame) -> tuple[float, float, float]:
    X = np.column_stack([m.s_base, m.mv_p2]); b, *_ = np.linalg.lstsq(X, m.sp, rcond=None)
    return float(b[0]), float(b[1]), float(m.s_base.std() / (X @ b).std())


def live_curves() -> dict:
    out = {}
    for f in sorted(CURVES.glob("curves_*.json")):
        for p in json.loads(f.read_text())["products"]:
            out[pd.Timestamp(p["delivery_start"])] = (np.asarray(p["price_eur_mwh"]), np.asarray(p["cumulative_supply_mw"]),
                                                      np.asarray(p["cumulative_demand_mw"]))
    return out


def tstat(x):
    x = np.asarray(x, float); return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def main(cache: Path):
    hist = pd.read_parquet(HERE / "out/exante_hist.parquet")
    c1, c2, sc = frozen_coefs(hist)
    print(f"frozen: Ŝ' = {sc:.3f}*({c1:.3f}*Ŝ + {c2:.3f}*mv)")
    L = pd.read_parquet(HERE / "out/live_h.parquet")
    dh = pd.read_json(cache / "v2rd_dhat.jsonl", lines=True); dh["delivery_utc"] = pd.to_datetime(dh.delivery_utc, utc=True)
    L = L.merge(dh.drop_duplicates("delivery_utc", keep="last")[["delivery_utc", "d_hat"]], on="delivery_utc", how="left")
    L = L.dropna(subset=["s_hat", "d_hat", "da", "real"]).reset_index(drop=True)
    cv = live_curves()
    view = L.set_index("delivery_utc")[["solar_da", "wind_da", "load_da", "th_ann"]]
    allview = pd.read_parquet(HERE / "out/live_h.parquet").set_index("delivery_utc")[["solar_da", "wind_da", "load_da", "th_ann"]]
    mv = []
    for t, s in zip(L.delivery_utc, L.s_hat):
        t2 = t - pd.Timedelta(days=2)
        if t2 not in cv or t2 not in allview.index:
            mv.append(np.nan); continue
        p, sup, dem = cv[t2]; a, b0 = allview.loc[t], allview.loc[t2]
        sup2 = sup + (a.solar_da + a.wind_da - b0.solar_da - b0.wind_da) + np.where(p > 0, a.th_ann - b0.th_ann, 0.0)
        mv.append(ct.expected_move(p, sup2, dem + (a.load_da - b0.load_da), s / ct.K_LIN, 1500))
    L["mv"] = mv
    L = L.dropna(subset=["mv"]).reset_index(drop=True)
    L["s_cand"] = sc * (c1 * L.s_hat + c2 * L.mv)
    L["day"] = L.delivery_utc.dt.date.astype(str)
    print("live hours", len(L), "days", L.day.nunique(), "side flips", np.mean(np.sign(L.s_cand) != np.sign(L.s_hat)).round(3),
          "corr(sp,Ŝ)", np.corrcoef(L.sp, L.s_hat)[0, 1].round(4), "corr(sp,Ŝ')", np.corrcoef(L.sp, L.s_cand)[0, 1].round(4))
    fn = sizer("agg20_0.5"); rows = []
    for r in L.itertuples(index=False):
        own = r.net if np.isfinite(r.net) else 0.0
        real0, da0 = r.real + KOWN * own, r.da - KDA * own
        for Lmw in (60.0, 180.0):
            for k, s in (("base", r.s_hat), ("curve_p2", r.s_cand)):
                ob = sorted(fn(s, r.d_hat, Lmw, 10, -500.0, 4000.0), key=lambda o: -o[1] if o[0] == "buy" else o[1])
                net = 0.0
                for side, lim, vol in ob:
                    sg = 1.0 if side == "buy" else -1.0
                    if (lim >= da0 + KDA * (net + sg * vol)) if sg > 0 else (lim <= da0 + KDA * (net + sg * vol)):
                        net += sg * vol
                    else:
                        break
                rows.append((r.day, Lmw, k, net * (real0 - KREAL * net - (da0 + KDA * net))))
    R = pd.DataFrame(rows, columns=["day", "MW", "variant", "pnl"]).groupby(["MW", "variant", "day"])["pnl"].sum()
    res = []
    for Lmw in (60.0, 180.0):
        b = R.loc[(Lmw, "base")]; d = (R.loc[(Lmw, "curve_p2")] - b).dropna(); n_ho = int(round(len(d) * 0.3))
        res.append({"MW": Lmw, "days": len(d), "base_eur_d": b.mean(), "delta_eur_d": d.mean(), "t": tstat(d),
                    "pct_pos": (d > 0).mean(), "holdout30_delta": d.iloc[-n_ho:].mean(), "holdout30_t": tstat(d.iloc[-n_ho:])})
        pd.DataFrame({"day": d.index, "delta": d.values}).to_csv(HERE / f"out/live_daily_curve_p2_{Lmw:g}.csv", index=False)
    res = pd.DataFrame(res); res.to_csv(HERE / "out/summary_live.csv", index=False)
    print(res.round(2).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sr"))
