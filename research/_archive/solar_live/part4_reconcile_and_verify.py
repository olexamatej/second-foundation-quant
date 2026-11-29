"""Part 4: Exact reconciliation with parent snapshot (69 rounds), exact iterative RAM v2rb shift
for 03-09..03-14, exact v2rb vs v2rd attribution on 03-09..03-22, 2025 DA_WEIGHTS from curves,
and historical Apr-Jun scaling at 60/180 MW. Read-only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1
from bot import _v2rb_core as core_b
from bot import strategy_v2 as sv2
from bot import strategy_v2rd as v2rd
from bot.features import DA_WEIGHTS, PROVIDERS

K_REAL = sv2.K_REAL


def section(t: str) -> None:
    print(f"\n{'=' * 80}\n{t}\n{'=' * 80}")


def load_all():
    by_r = {}
    for l in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if not r.get("voided_by"):
                by_r[r["round"]] = r
    by_d = {r["day"]: r for r in sorted(by_r.values(), key=lambda x: (x["day"], x.get("submitted_utc", "")))}

    dh = {}
    for l in (ROOT / "runs/live/v2rd_dhat.jsonl").read_text().splitlines():
        if l.strip():
            try:
                r = json.loads(l)
                dh[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
            except Exception:
                pass
    sh_log = {}
    for l in (ROOT / "runs/live/v2rb_shat.jsonl").read_text().splitlines():
        if l.strip():
            try:
                r = json.loads(l)
                sh_log[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["s_hat"])
            except Exception:
                pass
    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    seed["delivery_utc"] = pd.to_datetime(seed["delivery_utc"], utc=True)
    seed_s = pd.Series(seed["s_hat"].to_numpy(), index=pd.DatetimeIndex(seed["delivery_utc"]))

    rows = []
    for day, r in sorted(by_d.items()):
        for h in r["hours"]:
            hh = int(h["hour"])
            t = pd.Timestamp(f"{day} {hh:02d}:00", tz="UTC")
            sgn = 1.0 if h["side"] == "buy" else -1.0
            sp = (h["realised"] - h["da"]) if (h.get("realised") is not None and h.get("da") is not None) else np.nan
            rows.append({
                "day": day, "hour": hh, "delivery_utc": t,
                "submitted_utc": r.get("submitted_utc"),
                "side": h["side"], "sgn": sgn, "price": h["price"], "mw": h["mw"],
                "filled": h["filled"] or 0.0, "da": h["da"], "realised": h["realised"],
                "spread": sp, "pnl": h["pnl"],
                "d_hat": dh.get(t, np.nan), "s_hat_log": sh_log.get(t, np.nan),
            })
    H = pd.DataFrame(rows)
    H["block"] = np.where(H["hour"].isin(range(9, 16)), "09-15_solar",
                 np.where(H["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]), "19-04_night",
                 np.where(H["hour"].isin([5, 6, 7, 8]), "05-08_morn", "16-18_eve")))
    return by_d, H, dh, sh_log, seed_s


def main() -> None:
    by_d, H, dh_dict, sh_log, seed_s = load_all()

    section("1. RECONCILE WITH PARENT SNAPSHOT (69 SETTLED ROUNDS)")
    days_sorted = sorted(by_d.keys())
    for n in (69, 70, 71, 72, 73, len(days_sorted)):
        if n > len(days_sorted):
            continue
        ds = days_sorted[:n]
        sub = H[H["day"].isin(ds)]
        mar = sub[sub["day"] >= "2025-03-01"]
        print(f"n={n:2d} (last={ds[-1]}): total={sub['pnl'].sum():+10,.1f} | Mar tot={mar['pnl'].sum():+9,.1f} "
              f"09-15={mar[mar['block']=='09-15_solar']['pnl'].sum():+8,.1f} "
              f"19-04={mar[mar['block']=='19-04_night']['pnl'].sum():+8,.1f}")

    # Check Mar 01-12 (the 69-round snapshot) hour-by-hour for 19-04!
    mar12 = H[(H["day"] >= "2025-03-01") & (H["day"] <= "2025-03-12")].copy()
    mar12["wrong_fill"] = np.where((mar12["filled"] > 0) & (mar12["sgn"] * mar12["spread"] < 0), mar12["filled"], 0.0)
    print("\nMar 01-12 (exact 69-round parent snapshot) 19-04 UTC hour-by-hour:")
    g = mar12[mar12["block"] == "19-04_night"].groupby("hour")
    print(pd.DataFrame({
        "n": g.size(), "pnl": g["pnl"].sum(),
        "fill%": g["filled"].sum() / g["mw"].sum() * 100,
        "wrong%": g["wrong_fill"].sum() / g["filled"].sum().clip(lower=1e-9) * 100,
        "buy%": (mar12[mar12["block"] == "19-04_night"]["side"] == "buy").groupby(mar12[mar12["block"] == "19-04_night"]["hour"]).mean() * 100,
        "sp_mean": g["spread"].mean(),
    }).round(1).to_string())

    section("2. EXACT ITERATIVE RAM v2rb SHIFT RECONSTRUCTION (03-09..03-14) + PERSISTED (03-15..03-22)")
    hist_sp = v1.history_spreads()
    live_sp = H[["delivery_utc", "spread", "da"]].dropna(subset=["spread"])
    full_sp = pd.concat([hist_sp.assign(da=np.nan), live_sp], ignore_index=True).drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")

    # Simulate exact RAM store from 2025-03-09 (7e06166 went live at 20:36:10 -> first round after is 03-09 or 03-10!)
    # Check 03-09 submitted_utc = 20:36:05 (5s BEFORE 20:36:10 commit? Wait: git commit happens AFTER file edit!).
    # So v2rb could start on 03-09 OR 03-10. Let's simulate starting at 03-09 AND check!
    ram_store = seed_s.copy()
    rec_rows = []
    # 03-09..03-14 (RAM store) then 03-15..03-22 (bot restarted -> ram_store wiped back to seed_s, then live_file recorded!)
    for d in [d for d in days_sorted if "2025-03-09" <= d <= "2025-03-22"]:
        if d == "2025-03-15":
            # Bot restarted for 56839d7! RAM wiped back to seed_s!
            ram_store = seed_s.copy()
        dts = pd.Timestamp(d, tz="UTC")
        gate = dts - pd.Timedelta(hours=12)
        gs = full_sp[full_sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]
        b, nb = v2rd.bias(gs, gate, dh_dict)
        b_eff = b if (nb >= v2rd.MIN_HOURS and np.isfinite(b) and abs(b) <= v2rd.MAX_ABS_BIAS) else 0.0
        sh = core_b.shift(gs, ram_store, dts, 0.5, 10.0, 5, 15.0)
        sh_val = 0.0 if sh is None else sh
        dr = core_b.daily_residuals(gs, ram_store, dts)

        sub = H[H["day"] == d].copy()
        d_ref = sub["d_hat"] + b_eff
        imp_used = sub["sgn"] * ((sub["price"] - d_ref) * sub["sgn"] + K_REAL * sub["mw"])
        s_used = np.where(sub["mw"] < 19.999, sub["sgn"] * 2 * K_REAL * sub["mw"], imp_used)
        s_base = s_used - sh_val
        # On 03-15+, compare inverted s_base with actual s_hat_log!
        max_err = np.nanmax(np.abs(s_base - sub["s_hat_log"])) if sub["s_hat_log"].notna().any() else np.nan
        # Record s_base into ram_store (exact live behavior)
        if sub["s_hat_log"].notna().all():
            new_s = pd.Series(sub["s_hat_log"].to_numpy(), index=pd.DatetimeIndex(sub["delivery_utc"]))
        else:
            new_s = pd.Series(s_base, index=pd.DatetimeIndex(sub["delivery_utc"]))
        ram_store = pd.concat([ram_store[~ram_store.index.isin(new_s.index)], new_s]).sort_index()

        # Counterfactual v2rb (actual) vs v2rd (s_base, no shift)
        real0 = sub["realised"] + K_REAL * sub["sgn"] * sub["filled"]
        for row, su, sb, r0, drf in zip(sub.itertuples(), s_used, s_base, real0, d_ref):
            res_row = {"day": d, "hour": row.hour, "block": row.block, "spread": row.spread,
                       "s_used": su, "s_base": sb, "shift": sh_val, "bias": b_eff,
                       "max_inv_err": max_err, "n_res_days": len(dr), "last_res": str(dr.index.max().date()) if len(dr) else ""}
            for tag, shat in (("v2rb", su), ("v2rd", sb)):
                lad = sv2.ladder(shat, drf, 20.0, 1, -500.0, 4000.0)
                net = 0.0
                for sd, lim, vol in lad:
                    if (lim >= row.da) if sd == "buy" else (lim <= row.da):
                        net += vol if sd == "buy" else -vol
                res_row[f"pnl_{tag}"] = net * (r0 - K_REAL * net - row.da)
                res_row[f"fill_{tag}"] = abs(net)
                res_row[f"wrong_{tag}"] = abs(net) if net * row.spread < 0 else 0.0
                res_row[f"buy_{tag}"] = 1.0 if shat > 0 else 0.0
            rec_rows.append(res_row)

    DF = pd.DataFrame(rec_rows)
    print("Day-by-day reconstructed live v2rb shift vs v2rd counterfactual (03-09..03-22):")
    dd = DF.groupby("day").agg(
        shift=("shift", "first"), last_res=("last_res", "first"), n_res=("n_res_days", "first"),
        sp_mean=("spread", "mean"), s_base=("s_base", "mean"), s_used=("s_used", "mean"),
        pnl_v2rb=("pnl_v2rb", "sum"), pnl_v2rd=("pnl_v2rd", "sum"),
        flips=("s_used", lambda s: int((s * DF.loc[s.index, "s_base"] < 0).sum())),
        max_inv_err=("max_inv_err", "first"),
    )
    dd["diff"] = dd["pnl_v2rb"] - dd["pnl_v2rd"]
    print(dd.round(2).to_string())

    for wlab, sub in [("03-09..03-14 (RAM v2rb)", DF[DF["day"] <= "2025-03-14"]),
                      ("03-15..03-22 (persisted v2rb)", DF[DF["day"] >= "2025-03-15"]),
                      ("ALL v2rb 03-09..03-22", DF)]:
        print(f"\nSummary {wlab} ({sub['day'].nunique()} days):")
        for blk in ["ALL", "09-15_solar", "19-04_night", "05-08_morn", "16-18_eve"]:
            g = sub if blk == "ALL" else sub[sub["block"] == blk]
            p_rb, p_rd = g["pnl_v2rb"].sum(), g["pnl_v2rd"].sum()
            w_rb = g["wrong_v2rb"].sum() / max(1e-9, g["fill_v2rb"].sum()) * 100
            w_rd = g["wrong_v2rd"].sum() / max(1e-9, g["fill_v2rd"].sum()) * 100
            b_rb, b_rd = g["buy_v2rb"].mean() * 100, g["buy_v2rd"].mean() * 100
            fl = ((g["s_used"] * g["s_base"]) < 0).sum()
            print(f"  {blk:12s}: v2rb={p_rb:+8.0f} (wrong {w_rb:4.1f}%, buy {b_rb:4.1f}%) | "
                  f"v2rd={p_rd:+8.0f} (wrong {w_rd:4.1f}%, buy {b_rd:4.1f}%) | diff={p_rb-p_rd:+7.0f} flips={fl}")

    section("3. LIVE 2025 DA CURVES: VERIFY DA_WEIGHTS (Jan 1 - Feb 6)")
    cache = ROOT / "research/scripts/live_impact/cache"
    outl_l = [pd.DataFrame(json.loads(f.read_text())["outlook"]) for f in sorted(cache.glob("data_*.json"))]
    lo = pd.concat(outl_l).drop_duplicates("delivery_start", keep="last")
    lo["delivery_utc"] = pd.to_datetime(lo["delivery_start"], utc=True)
    lo = lo.set_index("delivery_utc").sort_index()
    c_rows = []
    for cf in sorted(cache.glob("curves_2025-*.json")):
        cd = json.loads(cf.read_text())
        for day_obj in cd.get("days", []):
            for p in day_obj.get("products", []):
                t = pd.Timestamp(p["delivery_start"]).tz_convert("UTC")
                sup = p.get("supply", [])
                ren = max((pt["cumulative_volume_mw"] for pt in sup if pt["price_eur_mwh"] <= 0.01), default=0.0)
                c_rows.append({"delivery_utc": t, "ren_mw": ren})
    if c_rows:
        cdf = pd.DataFrame(c_rows).drop_duplicates("delivery_utc").set_index("delivery_utc").join(lo, how="inner")
        # Subtract team sell bids at <= 0? Wait: live curves include team orders! Check median residual & refit.
        X = cdf[[f"solar_{p}" for p in PROVIDERS] + [f"wind_{p}" for p in PROVIDERS]].to_numpy()
        y = cdf["ren_mw"].to_numpy()
        w, *_ = np.linalg.lstsq(X, y, rcond=None)
        w_froz = np.array(list(DA_WEIGHTS["solar"]) + list(DA_WEIGHTS["wind"]))
        print(f"Live 2025 curves ({len(cdf)} hours, {cdf.index.min().date()}..{cdf.index.max().date()}):")
        print(f"  Refit solar weights: {np.round(w[:4], 4)} (sum={w[:4].sum():.4f}) vs frozen {DA_WEIGHTS['solar']}")
        print(f"  Refit wind  weights: {np.round(w[4:], 4)} (sum={w[4:].sum():.4f}) vs frozen {DA_WEIGHTS['wind']}")
        print(f"  Diff (curve_ren - frozen_blend): mean={(y - X @ w_froz).mean():+.1f} MW, sd={(y - X @ w_froz).std():.1f} MW, R2={1 - np.var(y - X @ w_froz)/np.var(y):.6f}")
    else:
        # Print nested structure of days[0]
        cf0 = sorted(cache.glob("curves_2025-*.json"))[0]
        cd = json.loads(cf0.read_text())
        d0 = cd["days"][0]
        print("days[0] keys:", list(d0.keys()))
        for k in list(d0.keys())[:4]:
            v = d0[k]
            print(" ", k, type(v), len(v) if hasattr(v, "__len__") else v, str(v[0])[:160] if isinstance(v, list) and v else "")

    section("4. HISTORICAL APR-JUN 2024 AT 20 / 60 / 180 MW (FROM research/drift_fix/out)")
    hfiles = sorted((ROOT / "research/drift_fix/out").glob("h_*.parquet"))
    if hfiles:
        HF = pd.concat([pd.read_parquet(f) for f in hfiles], ignore_index=True)
        HF["month"] = pd.to_datetime(HF["day"]).dt.month
        HF["ym"] = pd.to_datetime(HF["day"]).dt.strftime("%Y-%m")
        HF["block"] = np.where(HF["hour"].isin(range(9, 16)), "09-15",
                      np.where(HF["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]), "19-04", "other"))
        for v in ("v2r", "k0.5_hl10"):
            print(f"\nHistorical Apr-Jun 2024 (and Jun 2024 alone) for {v}:")
            for mw in (20.0, 60.0, 180.0):
                sub = HF[(HF["variant"] == v) & (HF["mw"] == mw) & (HF["ym"].isin(["2024-04", "2024-05", "2024-06"]))]
                dp = sub.groupby("day")["pnl"].sum()
                s_sol = sub[sub["block"] == "09-15"]["pnl"].sum()
                s_ngt = sub[sub["block"] == "19-04"]["pnl"].sum()
                jun = sub[sub["ym"] == "2024-06"]
                print(f"  {mw:3.0f} MW: Apr-Jun tot={dp.sum():+10,.0f} (09-15={s_sol:+9,.0f}, 19-04={s_ngt:+9,.0f}) | "
                      f"worst_day={dp.min():+9,.0f} ({dp.idxmin()}) | Jun 09-15={jun[jun['block']=='09-15']['pnl'].sum():+9,.0f} Jun tot={jun['pnl'].sum():+9,.0f}")
                # Worst 20-day rolling sum across ALL 2023-07..2024-12
                all_sub = HF[(HF["variant"] == v) & (HF["mw"] == mw)].groupby("day")["pnl"].sum()
                print(f"         Full hist (550d): worst_day={all_sub.min():+10,.0f} ({all_sub.idxmin()}), min_20d={all_sub.rolling(20).sum().min():+10,.0f}")


if __name__ == "__main__":
    main()
