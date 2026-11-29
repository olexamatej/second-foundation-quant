"""Backtest: v2rs book with the curve-model D-hat (and impact-aware size) vs v2rs with its own D-hat. Read-only.

History (550 d, 2023-07..2024-12): engine of research/capture_gap/levers.py (recorded v2rb Ŝ/D̂/shift,
zero-team curve re-clear with our whole book, realised − K·net). D_curve from out/budget_lag2.parquet
(template D-2, gate-legal forecasts + fuel quotes).
Live replay (shadow snapshot): Ŝ from v2rb_shat.jsonl, base D̂ from v2rd_dhat.jsonl, D_curve from
out/live/live_hours.parquet (template = stripped live curve of D-2, fuel ratio 1); own fill removed from DA/realised
and books re-filled with the linear KDA/KREAL model as in levers.live().

Variants: base | curve (D̂ := D_curve) | curve_plain (no +20 half) | curve_imp (curve + q ≤ |Ŝ|/2(K+k_h), k_h = predicted
180 MW slope / 180) | base_imp (base D̂ + same impact cap) | oracle_d (D̂ := true zero-team DA; diagnostic ceiling, not tradable).
Run: uv run python -I research/sim_curves/backtest.py [--snap /tmp/sfx/shadow]
"""
from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "sizing"))

import evaluate as ev  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

VARIANTS = ["base", "curve", "curve_plain", "curve_imp", "base_imp", "oracle_d"]
N = 10
LO, HI = -500.0, 4000.0
KREAL, KDA = 0.0195, 0.0087
K0 = 0.0195
V2RS = ev._sizer("agg20_0.5")
PLAIN = ev._sizer("top0")
_G: dict = {}


def book(name: str, s: float, d_base: float, d_curve: float, d_true: float, k_h: float, cap: float) -> list:
    if name == "base":
        return V2RS(s, d_base, cap, N, LO, HI)
    if name == "curve":
        return V2RS(s, d_curve, cap, N, LO, HI)
    if name == "curve_plain":
        return PLAIN(s, d_curve, cap, N, LO, HI)
    if name == "curve_imp":
        q = abs(s) / (2 * (K0 + max(k_h, 0.0))) if np.isfinite(s) else 0.0
        return V2RS(s, d_curve, min(cap, q), N, LO, HI)
    if name == "base_imp":
        q = abs(s) / (2 * (K0 + max(k_h, 0.0))) if np.isfinite(s) else 0.0
        return V2RS(s, d_base, min(cap, q), N, LO, HI)
    if name == "oracle_d":
        return V2RS(s, d_true, cap, N, LO, HI)
    raise ValueError(name)


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def settle_hist(job):
    name, L = job
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    out = {}
    for day, g in rec.groupby("day", sort=True):
        pnl = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index or not np.isfinite(px.at[t, "realised"]):
                continue
            kh = (r.imp_buy_pred if r.s_hat > 0 else r.imp_sell_pred) / 180.0
            ob = book(name, r.s_hat, r.d_hat + r.shift, r.pred, px.at[t, "da"], kh, L)
            if not ob:
                continue
            b0, p, fills = clear_book(*cv, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            pnl += net * (px.at[t, "realised"] - REALISED_K_IMBALANCE * net - px.at[t, "da"] - (p - b0))
        out[day] = pnl
    return name, L, pd.Series(out)


def history(limits) -> pd.DataFrame:
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    b = pd.read_parquet(HERE / "out/budget_lag2.parquet")[["pred", "imp_buy_pred", "imp_sell_pred"]]
    rec = rec.merge(b, left_on="delivery_utc", right_index=True, how="inner")
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(archive).set_index("delivery_utc")
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    res = {}
    with Pool(5, initializer=_init, initargs=(rec, px, curves)) as pool:
        for name, L, s in pool.imap_unordered(settle_hist, [(v, L) for L in limits for v in VARIANTS]):
            res[(name, L)] = s
            print("hist", name, L, round(s.sum()), flush=True)
    return pd.DataFrame(res)


def live(snap: Path, limits) -> pd.DataFrame:
    rounds = {}
    for line in (snap / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by") is None:
            rounds[r["day"]] = r  # last accepted revision per day
    rows = []
    for d, r in sorted(rounds.items()):
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            sg = 1.0 if h["side"] == "buy" else -1.0
            rows.append(dict(day=d, t=pd.Timestamp(f"{d} {int(h['hour']):02d}:00", tz="UTC"), own=sg * (h.get("filled") or 0.0),
                             da=h["da"], realised=h["realised"]))
    H = pd.DataFrame(rows).set_index("t")
    S = pd.read_json(snap / "v2rb_shat.jsonl", lines=True)
    S = S.assign(t=pd.to_datetime(S.delivery_utc, utc=True)).drop_duplicates("t", keep="last").set_index("t")["s_hat"]
    Dh = pd.read_json(snap / "v2rd_dhat.jsonl", lines=True)
    Dh = Dh.assign(t=pd.to_datetime(Dh.delivery_utc, utc=True)).drop_duplicates("t", keep="last").set_index("t")["d_hat"]
    lv = pd.read_parquet(HERE / "out/live/live_hours.parquet")
    H = H.join(S).join(Dh).join(lv[["da0_pred", "da0_strip", "imp_buy_pred", "imp_sell_pred"]]).dropna()
    res: dict = {}
    for r in H.itertuples():
        real0, da0 = r.realised + KREAL * r.own, r.da - KDA * r.own
        kh = (r.imp_buy_pred if r.s_hat > 0 else r.imp_sell_pred) / 180.0
        for v in VARIANTS:
            for L in limits:
                ob = book(v, r.s_hat, r.d_hat, r.da0_pred, r.da0_strip, kh, L)
                ob = sorted(ob, key=lambda o: -o[1] if o[0] == "buy" else o[1])
                net = 0.0
                for sd, lim, vol in ob:
                    sgn = 1.0 if sd == "buy" else -1.0
                    dap = da0 + KDA * (net + sgn * vol)
                    if (lim >= dap) if sgn > 0 else (lim <= dap):
                        net += sgn * vol
                    else:
                        break
                res.setdefault((v, L), {}).setdefault(r.day, 0.0)
                res[(v, L)][r.day] += net * (real0 - KREAL * net - (da0 + KDA * net))
    return pd.DataFrame(res)


def stats(d: pd.Series) -> dict:
    d = d.dropna()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if len(d) > 2 and d.std() > 0 else np.nan
    se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 2 else np.nan
    return dict(n=len(d), mean=round(d.mean(), 1), lo95=round(d.mean() - 1.96 * se, 1), hi95=round(d.mean() + 1.96 * se, 1),
                t=round(float(t), 2), pos=round(100 * float((d > 0).mean()), 1))


def summarize(P: pd.DataFrame, tag: str, limits) -> pd.DataFrame:
    rows = []
    cut = int(len(P) * 0.7)
    for v in VARIANTS[1:]:
        for L in limits:
            d = P[(v, L)] - P[("base", L)]
            row = dict(src=tag, variant=v, mw=L, base_mean=round(P[("base", L)].mean()), var_mean=round(P[(v, L)].mean()), **stats(d))
            row |= {f"ho_{k}": x for k, x in stats(d.iloc[cut:]).items() if k in ("n", "mean", "t")}
            if tag == "hist":
                idx = pd.to_datetime(P.index)
                for qn, x in d.groupby(idx.to_period("Q").astype(str)):
                    row[qn] = round(x.mean())
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snap", type=Path, default=Path("/tmp/sfx/shadow"))
    ap.add_argument("--skip-hist", action="store_true")
    a = ap.parse_args()
    limits = [60.0, 180.0]
    pd.set_option("display.width", 250)
    L = live(a.snap, limits)
    L.to_csv(HERE / "out/live_daily.csv")
    SL = summarize(L, "live", limits)
    print(SL.to_string(), flush=True)
    out = [SL]
    if not a.skip_hist:
        Hh = history(limits)
        Hh.to_csv(HERE / "out/hist_daily.csv")
        SH = summarize(Hh, "hist", limits)
        print(SH.to_string())
        out.insert(0, SH)
    pd.concat(out).to_csv(HERE / "summary.csv", index=False)


if __name__ == "__main__":
    main()
