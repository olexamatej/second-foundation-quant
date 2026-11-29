"""Attribute live 60 MW days to v2rs components by inverting the logged book (no bot code is run).

For every live 60 MW hour the v2rs ladder prices are p = (D̂ + b) + sgn·(|Ŝ'| − 2K(i−½)qF/m + off), so the
passive tranche nearest the money gives the exact live signal

    Ŝ' = p1 − (D̂ + b) + sgn·K·qF/m        (K = v2.K_REAL = 0.0195, qF = passive MW, m = passive count)

D̂ is the bot's own stored value (runs/live/v2rd_dhat.jsonl, last row per hour), b = mean(DA − D̂) over the 7 days
before the gate (strategy_v2rd.bias). Ŝ_v2r is the bot's own store (runs/live/v2rb_shat.jsonl + the seed
research/drift_fix/shat_v2r_live.parquet) and the drift shift is recomputed with bot/_v2rb_core.shift (pure).
Then O = Ŝ' − Ŝ_v2r − shift is the overlay sum (wind level + thermal nuc; solar is off and fuel only moves limits).
O splits into a per-day constant (wind: one scalar a day) and the hour-varying rest (thermal: 0 where no NUC returns).

Counterfactual books: a variant changes Ŝ, so an hour whose sign flips trades the other side. Settlement is approx:
a flipped hour gets −(logged PnL of that hour) (same volume, opposite side, filled, no extra impact) and an unflipped
hour keeps its logged PnL. The +20 aggression is checked separately by re-settling only the passive half
(fill iff DA crosses the limit) — no curves for live days locally, so every number here is flagged APPROX.

  python3 research/sf60_diag/overlays/decompose.py /tmp/sf60     (pnl.jsonl, v2rb_shat.jsonl, v2rd_dhat.jsonl)
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot import _v2rb_core as core  # noqa: E402  (pure functions only)

K_REAL = 0.0195
HL, MIN_DAYS, CAP, KDRIFT = 10.0, 5, 15.0, 0.5


def last_rows(path: Path, key: str) -> pd.Series:
    out = {}
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
            out[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r[key])
        except Exception:
            continue
    return pd.Series(out).sort_index()


def main(src: Path) -> None:
    pnl = {}
    for line in (src / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            pnl[r["day"]] = r
    days60 = sorted(d for d, r in pnl.items() if r["n_orders"] > 48 and r["day"] <= "2025-08-29")

    # Hourly DA / realised for every logged hour (all 24 h on most days).
    hourly = {}
    for d, r in pnl.items():
        for h in r["hours"]:
            if h.get("realised") is not None:
                hourly[pd.Timestamp(f"{d}T{int(h['hour']):02d}:00", tz="UTC")] = (h["da"], h["realised"])
    hx = pd.DataFrame.from_dict(hourly, orient="index", columns=["da", "realised"]).sort_index()
    spreads = pd.DataFrame({"delivery_utc": hx.index, "da": hx["da"].to_numpy(), "spread": (hx["realised"] - hx["da"]).to_numpy()})

    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    seed = pd.Series(seed["s_hat"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(seed["delivery_utc"], utc=True)))
    live = last_rows(src / "v2rb_shat.jsonl", "s_hat")
    shat = pd.concat([seed[~seed.index.isin(live.index)], live]).sort_index()
    dhat = last_rows(src / "v2rd_dhat.jsonl", "d_hat")
    # FUEL_LIMITS rewrote limits on fuel-active sides; fuel_anchor.json keeps (hour, side, mw, base, fuel) per day.
    anchor = json.loads((src / "fuel_anchor.json").read_text())["days"] if (src / "fuel_anchor.json").exists() else {}
    fuel_sides = {}
    for line in (src / "bot.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r.get("fuel_anchor") and r.get("day"):
            fuel_sides[r["day"]] = set(r["fuel_anchor"].get("sides", []))

    rows = []
    for d in days60:
        day = pd.Timestamp(d, tz="UTC")
        gate = day - pd.Timedelta(hours=12)
        w = hx[(hx.index >= gate - pd.Timedelta(days=7)) & (hx.index + pd.Timedelta(hours=1) <= gate)]
        dd = dhat.reindex(w.index)
        ok = dd.notna()
        b = float((w["da"][ok] - dd[ok]).mean()) if ok.sum() >= 12 else 0.0
        if not np.isfinite(b) or abs(b) > 100:
            b = 0.0
        sh = core.shift(spreads, shat, day, KDRIFT, HL, MIN_DAYS, CAP)
        sh = 0.0 if sh is None else sh
        base_of = defaultdict(list)
        for hr_, sd_, mw_, old_, new_ in anchor.get(d, []):
            base_of[(hr_, sd_, round(new_, 2))].append(old_)
        by_hour = defaultdict(list)
        for h in pnl[d]["hours"]:
            h = dict(h)
            h["base_price"] = h["price"]
            h["pnl_nofuel"] = h["pnl"]
            if h["side"] in fuel_sides.get(d, set()):
                olds = base_of.get((int(h["hour"]), h["side"], round(h["price"], 2)))
                if not olds:
                    raise ValueError(f"no fuel base limit for {d} {h}")
                h["base_price"] = olds.pop(0)
                sg = 1.0 if h["side"] == "buy" else -1.0
                fill = (sg > 0 and h["da"] <= h["base_price"]) or (sg < 0 and h["da"] >= h["base_price"])
                h["pnl_nofuel"] = sg * h["mw"] * (h["realised"] - h["da"]) if fill else 0.0
            by_hour[int(h["hour"])].append(h)
        for hr, orders in by_hour.items():
            t = day + pd.Timedelta(hours=hr)
            side = orders[0]["side"]
            sgn = 1.0 if side == "buy" else -1.0
            px = np.array([o["base_price"] for o in orders])
            # passive half = the less aggressive cluster (aggressive ones sit 20 EUR further in sgn direction)
            edge = px.max() if sgn < 0 else px.min()
            passive = [o for o in orders if abs(o["base_price"] - edge) < 10]
            aggr = [o for o in orders if abs(o["base_price"] - edge) >= 10]
            pp = np.array([o["base_price"] for o in passive])
            p1 = pp.max() if sgn > 0 else pp.min()
            qf = sum(o["mw"] for o in passive)
            m = len(passive)
            s_live = p1 - (dhat.get(t, np.nan) + b) + sgn * K_REAL * qf / m
            da, real = orders[0]["da"], orders[0]["realised"]
            pnl_h = sum(o["pnl"] for o in orders)
            pnl_nofuel = sum(o["pnl_nofuel"] for o in orders)
            pnl_passive = sum(o["pnl"] for o in passive)
            # passive-only book at full size: each passive tranche doubled (same limits), fill iff DA crosses
            mw_all = sum(o["mw"] for o in orders)
            pnl_noaggr = sum(sgn * o["mw"] * 2 * (real - da) for o in passive
                             if (sgn > 0 and da <= o["base_price"]) or (sgn < 0 and da >= o["base_price"]))
            rows.append(dict(day=d, hour=hr, side=side, s_live=s_live, s_v2r=shat.get(t, np.nan), shift=sh, b=b,
                             spread=real - da, pnl=pnl_h, pnl_nofuel=pnl_nofuel, pnl_passive=pnl_passive, pnl_noaggr=pnl_noaggr, mw=mw_all,
                             n_aggr=len(aggr), n_passive=m))
    df = pd.DataFrame(rows)
    df["overlay"] = df["s_live"] - df["s_v2r"] - df["shift"]
    df["wind_c"] = df.groupby("day")["overlay"].transform("median")  # per-day constant part
    df["thermal_v"] = df["overlay"] - df["wind_c"]
    df.to_csv(Path(__file__).parent / "hours.csv", index=False)

    sign_live = np.sign(df["s_live"])
    assert (sign_live == np.where(df["side"] == "buy", 1, -1)).mean() > 0.99, "inversion does not reproduce sides"

    def variant(s):
        flip = np.sign(s) != sign_live
        return np.where(flip, -df["pnl"], df["pnl"]), flip

    variants = {
        "live (v2rs+wind+thermal)": df["s_live"],
        "no thermal": df["s_live"] - df["thermal_v"],
        "no wind": df["s_live"] - df["wind_c"],
        "no wind, no thermal (v2rs)": df["s_v2r"] + df["shift"],
        "no drift shift (keep overlays)": df["s_live"] - df["shift"],
        "v2r only (no shift, no overlays)": df["s_v2r"],
    }
    print(f"60 MW days {days60[0]}..{days60[-1]} n={len(days60)}  hours={len(df)}  APPROX settlement (see doc)")
    print(f"live logged total {df['pnl'].sum():,.0f}")
    print("\nper-day components (EUR/MWh, means):")
    per = df.groupby("day").agg(pnl=("pnl", "sum"), shift=("shift", "first"), b=("b", "first"),
                                wind_c=("wind_c", "first"), thermal_abs=("thermal_v", lambda x: np.abs(x).mean()),
                                s_v2r=("s_v2r", "mean"), s_live=("s_live", "mean"), spread=("spread", "mean"))
    print(per.round(1).to_string())
    print("\nvariant                              total      Δ vs live   t(daily Δ)  flipped h  days+/-  drop-top5 Δ")
    base = df.groupby("day")["pnl"].sum()
    out = {}
    for name, s in variants.items():
        p, flip = variant(s)
        dd = pd.Series(p, index=df.index).groupby(df["day"]).sum() - base
        out[name] = dd
        t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd)) if dd.std() > 0 else float("nan")
        trimmed = dd.drop(dd.nlargest(5).index).sum()
        print(f"{name:34s} {p.sum():11,.0f} {dd.sum():11,.0f} {t:10.2f} {int(flip.sum()):9d}  {(dd>0).sum():3d}/{(dd<0).sum():<3d} {trimmed:11,.0f}")
    dd = df.groupby("day")["pnl_nofuel"].sum() - base
    t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd))
    print(f"{'no FUEL_LIMITS (base limits)':34s} {df['pnl_nofuel'].sum():11,.0f} {dd.sum():11,.0f} {t:10.2f}  (limits only, sides unchanged)")
    print("\n+20 aggression (passive half re-sized to full q, fill iff DA crosses limit):")
    dd = df.groupby("day")["pnl_noaggr"].sum() - base
    t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd))
    print(f"  no +20: total {df['pnl_noaggr'].sum():,.0f}  Δ {dd.sum():,.0f}  t {t:.2f}  days +{(dd>0).sum()}/-{(dd<0).sum()}"
          f"  drop-top5 Δ {dd.drop(dd.nlargest(5).index).sum():,.0f}")

    night = df["hour"].isin([0, 1, 2, 3, 4, 5, 20, 21, 22, 23])
    print("\nnight (0-5,20-23) vs day hours: live pnl, hit, mean |Ŝ'|, mean |Ŝ_v2r+shift|, mean overlay")
    for nm, msk in (("night", night), ("day", ~night)):
        x = df[msk]
        hit = (np.sign(x["s_live"]) == np.sign(x["spread"])).mean()
        hit0 = (np.sign(x["s_v2r"] + x["shift"]) == np.sign(x["spread"])).mean()
        print(f"  {nm:5s} pnl {x['pnl'].sum():11,.0f}  hit live {hit:.3f}  hit v2rs-core {hit0:.3f}  |S'| {x['s_live'].abs().mean():.1f}"
              f"  |core| {(x['s_v2r']+x['shift']).abs().mean():.1f}  overlay {x['overlay'].mean():+.1f}  wind_c {x['wind_c'].mean():+.1f}"
              f"  shift {x['shift'].mean():+.1f}  spread {x['spread'].mean():+.1f}")
    bad = ["2025-08-16", "2025-08-19", "2025-08-24", "2025-08-26"]
    print("\nbad days: hours where each component flipped the side, and its EUR effect (Δ = variant − live)")
    for d in bad:
        x = df[df["day"] == d]
        core_s = x["s_v2r"] + x["shift"]
        print(f"  {d}: live {x['pnl'].sum():9,.0f}  spread mean {x['spread'].mean():+.1f}  Ŝ_v2r mean {x['s_v2r'].mean():+.1f}"
              f"  shift {x['shift'].iloc[0]:+.1f}  wind_c {x['wind_c'].iloc[0]:+.1f}  hit core {(np.sign(core_s)==np.sign(x['spread'])).mean():.2f}"
              f"  hit v2r {(np.sign(x['s_v2r'])==np.sign(x['spread'])).mean():.2f}  "
              + "  ".join(f"{n.split(' (')[0]} {out[n][d]:+,.0f}" for n in list(variants)[1:]))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sf60"))
