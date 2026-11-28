"""Stage 2: settle paired OFF/ON v2rs books against the LIVE DA curves and live realised prices.

Input: out/hours.parquet (build.py), research/scripts/live_impact/cache/curves_*.json (all teams' orders),
$SF_SNAP/pnl.jsonl (live orders, fills, DA, realised). Read-only, no API.

Live constraint is 1 order per side per product (every live round has 24 orders), so v2rs = v2.ladder (v2rs.ladder
falls back to it for n < 2): one order, q = min(cap, |Ŝ|/(2·0.0195)), limit = D̂ + bias + sgn·(|Ŝ| − 0.0195·q).
Settlement per hour: remove our live order from the curve, add the counterfactual order, re-clear with
bot/impact.clear_with_order → (DA', filled). Realised' = realised_live + 0.028·(own live net) − 0.028·(new net).
PnL = sgn · filled · (realised' − DA'). Caps 20 (live) / 60 / 180 MW.

Placebo: the adjustment vector rolled ±2 h within the day. Output: out/*.csv + printed report.

  .venv/bin/python research/solar_live_eval/evaluate.py
"""
from __future__ import annotations

import json, os, sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.impact import clear, clear_with_order  # noqa: E402

C = ROOT / "research/scripts/live_impact/cache"
OUT = Path(__file__).resolve().parent / "out"
SNAP = Path(os.environ.get("SF_SNAP", "/tmp/sfx/snapI"))
KREAL, KLAD, LO, HI = 0.028, 0.0195, -500.0, 4000.0
DAY_FROM = "2025-01-29"  # live feeds in the bot from 01-29 (bot.jsonl)
DEPLOY_DAY = "2025-04-29"  # rev 2 of 04-29 at 21:27:45 UTC was the first book with the solar term
CAPS = (20.0, 60.0, 180.0)


def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float("nan")


def live_orders() -> dict:
    best = {}
    for line in (SNAP / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by") is None and (r["day"] not in best or r["revision"] >= best[r["day"]]["revision"]):
            best[r["day"]] = r
    out = {}
    for d, r in best.items():
        for h in r["hours"]:
            out[pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC")] = h | {"strategy": r["strategy"], "revision": r["revision"]}
    return out


def curves() -> dict:
    out = {}
    for f in sorted(C.glob("curves_*.json")):
        for p in json.loads(f.read_text())["products"]:
            out[pd.Timestamp(p["delivery_start"]).tz_convert("UTC")] = tuple(
                np.asarray(p[k], float) for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
    return out


def remove_order(p, s, d, side, mw, price):
    if side == "buy":
        return p, s, d - mw * (p <= price)
    return p, s - mw * (p >= price), d


def order(s_hat: float, ref: float, cap: float):
    if not np.isfinite(s_hat) or s_hat == 0:
        return None
    sg = 1.0 if s_hat > 0 else -1.0
    q = min(cap, abs(s_hat) / (2 * KLAD))
    q = float(np.floor(q * 1000) / 1000)
    return ("buy" if sg > 0 else "sell", round(float(min(HI, max(LO, ref + sg * (abs(s_hat) - KLAD * q)))), 2), q)


def settle(o, curve, real0):
    if o is None or o[2] <= 0:
        return 0.0, 0.0
    side, lim, q = o
    da, f = clear_with_order(*curve, side, q, lim)
    sg = 1.0 if side == "buy" else -1.0
    return sg * f * (real0 - KREAL * sg * f - da), f


def main():
    H = pd.read_parquet(OUT / "hours.parquet")
    H = H[H.day >= DAY_FROM].reset_index(drop=True)
    H["delivery_utc"] = pd.to_datetime(H["delivery_utc"], utc=True)
    lo, cv = live_orders(), curves()
    adj24 = H.pivot(index="day", columns="hour", values="adj")
    for k in (-2, 2):  # placebo: hour h gets adj of hour h-k
        H[f"adj_pl{k:+d}"] = [adj24.loc[r.day, (r.hour - k) % 24] for r in H.itertuples()]
    books = {"off": H.s_off, "on": H.s_on, "pl-2": H.s_off + H["adj_pl-2"], "pl+2": H.s_off + H["adj_pl+2"]}
    rows, check = [], []
    for i, r in enumerate(H.itertuples(index=False)):
        h, curve = lo.get(r.delivery_utc), cv.get(r.delivery_utc)
        if h is None or curve is None or h.get("realised") is None:
            continue
        p, s, d = curve
        sg_l = 1.0 if h["side"] == "buy" else -1.0
        own = sg_l * (h["filled"] or 0.0)
        c0 = remove_order(p, s, d, h["side"], h["mw"], h["price"])
        da0 = clear(*c0)[0]
        real0 = h["realised"] + KREAL * own
        da_re, f_re = clear_with_order(*c0, h["side"], h["mw"], h["price"])
        ref = r.d_hat + r.bias
        rec = {"day": r.day, "hour": r.hour, "spread0": real0 - da0, "s_off": r.s_off, "s_on": r.s_on, "adj": r.adj}
        on20 = order(r.s_on, ref, 20.0)
        off20 = order(r.s_off, ref, 20.0)
        check.append({"day": r.day, "hour": r.hour, "strategy": h["strategy"], "live_side": h["side"], "live_price": h["price"],
                      "live_mw": h["mw"], "on_side": on20[0], "on_price": on20[1], "off_side": off20[0], "off_price": off20[1],
                      "da_logged": h["da"], "da_reclear": da_re, "fill_logged": h["filled"], "fill_reclear": f_re})
        for cap in CAPS:
            for k, sv in books.items():
                pnl, f = settle(order(sv.iat[i], ref, cap), c0, real0)
                rec[f"pnl_{k}_{int(cap)}"], rec[f"f_{k}_{int(cap)}"] = pnl, f
        rows.append(rec)
    R, K = pd.DataFrame(rows), pd.DataFrame(check)
    R.to_csv(OUT / "hours_settled.csv", index=False); K.to_csv(OUT / "reproduction.csv", index=False)
    R["period"] = np.where(R.day >= DEPLOY_DAY, "post", "retro")
    K["period"] = np.where(K.day >= DEPLOY_DAY, "post", "retro")

    print("== reproduction (20 MW, 1 order) ==")
    print(f"re-clear with live order back in: max|DA−logged| {np.nanmax(np.abs(K.da_reclear - K.da_logged)):.4f}, "
          f"max|fill−logged| {np.nanmax(np.abs(K.fill_reclear - K.fill_logged)):.4f}  (n={len(K)})")
    for name, sel, col in (("post-deploy vs ON", K.period == "post", "on"),
                           ("pre-deploy v2rs days vs OFF", (K.period == "retro") & K.strategy.eq("v2rs"), "off"),
                           ("post-deploy vs OFF (control)", K.period == "post", "off")):
        k = K[sel]
        print(f"{name:30s} hours {len(k)}  side match {(k.live_side == k[col + '_side']).mean():.3f}  "
              f"price max|Δ| {np.abs(k.live_price - k[col + '_price']).max():.3f}  mean|Δ| {np.abs(k.live_price - k[col + '_price']).mean():.3f}")

    out = []
    for cap in map(int, CAPS):
        for k in ("on", "pl-2", "pl+2"):
            R[f"d_{k}_{cap}"] = R[f"pnl_{k}_{cap}"] - R[f"pnl_off_{cap}"]
        for per in ("retro", "post", "all"):
            sub = R if per == "all" else R[R.period == per]
            for blk, bs in (("all", sub), ("09-15", sub[sub.hour.between(9, 15)]), ("other", sub[~sub.hour.between(9, 15)])):
                for k in ("on", "pl-2", "pl+2"):
                    dd = bs.groupby("day")[f"d_{k}_{cap}"].sum()
                    out.append({"MW": cap, "period": per, "hours": blk, "book": k, "days": len(dd),
                                "off_eur_d": bs.groupby("day")[f"pnl_off_{cap}"].sum().mean(), "delta_eur_d": dd.mean(),
                                "t": tstat(dd), "pct_pos": (dd > 0).mean(), "pct_neg": (dd < 0).mean()})
    S = pd.DataFrame(out); S.to_csv(OUT / "summary.csv", index=False)
    pd.set_option("display.width", 220)
    print("\n== daily Δ(book − OFF) €/day ==")
    print(S[S.hours == "all"].round(2).to_string(index=False))
    print("\n== by hour block (ON) ==")
    print(S[(S.book == "on") & (S.hours != "all")].round(2).to_string(index=False))

    R["month"] = R.day.str[:7]
    mo = []
    for cap in map(int, CAPS):
        for m, g in R.groupby("month"):
            dd = g.groupby("day")[f"d_on_{cap}"].sum()
            mo.append({"MW": cap, "month": m, "days": len(dd), "delta_eur_d": dd.mean(), "t": tstat(dd), "pct_pos": (dd > 0).mean()})
    M = pd.DataFrame(mo); M.to_csv(OUT / "monthly.csv", index=False)
    print("\n== by month (ON − OFF) ==")
    print(M.round(2).to_string(index=False))

    print("\n== flip hours (sign ON ≠ sign OFF) ==")
    fl = []
    for k, col in (("on", "s_on"), ("pl-2", None), ("pl+2", None)):
        sv = R.s_on if k == "on" else R.s_off + H.set_index(["day", "hour"])[f"adj_pl{k[2:]}"].reindex(
            pd.MultiIndex.from_frame(R[["day", "hour"]])).to_numpy()
        flip = np.sign(sv) != np.sign(R.s_off)
        for per in ("retro", "post", "all"):
            sel = flip & ((R.period == per) if per != "all" else True)
            hit = (np.sign(R.spread0[sel]) == np.sign(sv[sel]))
            fl.append({"book": k, "period": per, "flipped_h": int(sel.sum()), "hit_rate": hit.mean(),
                       "flip_h_per_day": sel.sum() / R[(R.period == per) if per != "all" else slice(None)].day.nunique(),
                       "mean|spread|": R.spread0[sel].abs().mean(),
                       "share_09_15": R.hour[sel].between(9, 15).mean()})
    F = pd.DataFrame(fl); F.to_csv(OUT / "flips.csv", index=False)
    print(F.round(3).to_string(index=False))
    for per in ("retro", "post", "all"):
        sub = R if per == "all" else R[R.period == per]
        print(f"sign accuracy {per:5s}: OFF {(np.sign(sub.spread0) == np.sign(sub.s_off)).mean():.3f}  "
              f"ON {(np.sign(sub.spread0) == np.sign(sub.s_on)).mean():.3f}  corr(adj, spread0 − s_off) "
              f"{np.corrcoef(sub.adj, sub.spread0 - sub.s_off)[0, 1]:+.3f}")


if __name__ == "__main__":
    main()
