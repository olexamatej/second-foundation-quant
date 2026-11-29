"""True Out-of-Sample (OOS) evaluation on holdout 2026-04-26..2026-08-25.

Uses research/deep_audit/r3_N3/common.py pointed at research/deep_audit/r3_OOS/out.
Tests ONLY the pre-registered frozen candidates from N3 and R2V6, plus edge health
and crowd~S_hat slope by month.
"""
from __future__ import annotations

import glob
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/deep_audit/r3_N3"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from prep import anchor, strip  # noqa: E402

OUT = ROOT / "research/deep_audit/r3_OOS/out"
SCRATCH = Path("/tmp/r3_OOS")
SCRATCH.mkdir(parents=True, exist_ok=True)
common.NH = OUT

HOLDOUT_START = "2026-04-26"
HOLDOUT_END = "2026-08-25"  # last day with live_forecasts feeds
MONTHS = ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08"]
LO, HI = common.LO, common.HI


def oos_daily_stats(dh_series: pd.Series):
    """Paired daily delta stats + per-month means on the holdout."""
    d = dh_series.groupby(dh_series.index.floor("D")).sum()
    n = len(d)
    mean = float(d.mean())
    tot = float(d.sum())
    t = common.hac_t(d.to_numpy())
    ex5 = float(d.drop(d.nlargest(5).index).sum()) if n > 5 else np.nan
    ex5_mean = float(d.drop(d.nlargest(5).index).mean()) if n > 5 else np.nan
    pos_all = float((d > 0).mean())
    nz = d[d.abs() > 1e-6]
    pos_nz = float((nz > 0).mean()) if len(nz) else np.nan
    ym = d.index.strftime("%Y-%m")
    mmeans = {}
    for m in MONTHS:
        x = d[ym == m]
        mmeans[m] = float(x.mean()) if len(x) else np.nan
    signs_5 = "".join("+" if mmeans[m] > 0 else ("-" if mmeans[m] < 0 else "0") for m in MONTHS)
    signs_4 = "".join("+" if mmeans[m] > 0 else ("-" if mmeans[m] < 0 else "0") for m in MONTHS[1:])
    return dict(
        n=n, mean=mean, t=t, tot=tot, ex5=ex5, ex5_mean=ex5_mean,
        pos_all=pos_all, pos_nz=pos_nz, nz_days=len(nz),
        mmeans=mmeans, signs_5=signs_5, signs_4=signs_4,
    )


def ols(y, Xs):
    X = np.column_stack([np.ones(len(y))] + list(Xs))
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b
    cov = np.linalg.pinv(X.T @ X) * (r @ r) / max(1, len(y) - X.shape[1])
    return b, b / np.sqrt(np.maximum(np.diag(cov), 1e-30))


def eval_night_holdout(sh: pd.DataFrame):
    """Re-clear 00-05 UTC night hours on holdout days (2026-04-26..2026-08-25) using live curves + v2rd_dhat."""
    # Load d_hat log
    dhat = {}
    for line in open(ROOT / "runs/live/v2rd_dhat.jsonl"):
        try:
            r = json.loads(line)
            dhat[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
        except Exception:
            continue
    # Load market realised & DA prices from rd_*.json
    mk, da_map = {}, {}
    for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
        for m in json.load(open(f))["market"]:
            t = pd.Timestamp(m["delivery_start"]).tz_convert("UTC")
            if m.get("day_ahead_price_eur_mwh") is not None:
                da_map[t] = float(m["day_ahead_price_eur_mwh"])
            if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
                mk[t] = float(m["settlement_price_eur_mwh"])
    da_s = pd.Series(da_map).sort_index()
    da_df = pd.DataFrame({"delivery_utc": da_s.index, "da": da_s.to_numpy()})

    # Load pnl.jsonl to strip any night orders on the few days where night was traded
    L = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        L[r["round"]] = r

    nrecs = []
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
        day = Path(f).stem.split("_")[1]
        if day < HOLDOUT_START or day > HOLDOUT_END:
            continue
        c = json.load(open(f))
        lg = L.get(c["days"][0]["source_round_id"])
        if not lg:
            continue  # match exact same 95 holdout days as hours_base
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)

        gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
        sp_win = da_df[(da_df["delivery_utc"] >= gate - pd.Timedelta(days=8)) & (da_df["delivery_utc"] < gate)]
        b, nb = v2rd.bias(sp_win, gate, dhat)
        if nb < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0

        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            hr = t.hour
            if hr >= 6 or t not in sh.index or t not in mk or t not in dhat:
                continue
            s = float(sh.loc[t, "s_final"])
            if not np.isfinite(s) or s == 0.0:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            rows = byh.get(hr, [])
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            if orders:
                Sb, Db = strip(p, S, D, orders)
                fills_log = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
                sg = 1.0 if orders[0][0] == "buy" else -1.0
                d_anc = anchor(orders) - sg * abs(s) if len(orders) == 10 else dhat[t] + b
            else:
                Sb, Db = S, D
                fills_log = 0.0
                d_anc = dhat[t] + b
            nrecs.append(dict(t=t, day=day, hour=hr, p=p, S=Sb, D=Db, d=d_anc, s=s,
                              real=float(mk[t]), net_act=float(fills_log),
                              spread=float(mk[t] - da_map.get(t, np.nan))))

    NH_df = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in nrecs]).set_index("t")
    print(f"\n=== NIGHT 00-05 UTC HOLDOUT RE-CLEAR ({len(NH_df)} hours, {NH_df.day.nunique()} days) ===")
    print(f"  Night raw signal: corr(S_hat, spread)={np.corrcoef(NH_df.s, NH_df.spread)[0,1]:+.3f}, "
          f"mean edge(sign*spread)={(np.sign(NH_df.s)*NH_df.spread).mean():+.2f} EUR/MWh")
    for cap in (60.0, 180.0):
        n_v, pb_v = common.reclear_book(nrecs, common.standard_book_fn(NH_df["s"].to_numpy(), cap))
        for gname, g in [("x1 (g0)", 0.0), ("x2 (g.31)", 0.31), ("x3 (g.42)", 0.42)]:
            # PnL of trading night hours; value of night-OFF filter is -PnL(night)
            pnl_night = pd.Series(
                n_v * (NH_df["real"].to_numpy() - 0.0195 * (n_v - NH_df["net_act"].to_numpy()) - g * NH_df["s"].to_numpy() - pb_v),
                index=NH_df.index,
            )
            st_off = oos_daily_stats(-pnl_night)  # positive = night-OFF filter HELPS
            mstr = " / ".join(f"{m[5:]}:{st_off['mmeans'][m]:+,.0f}" for m in MONTHS)
            print(f"  Night-OFF value @cap={cap:3.0f} {gname:10s}: {st_off['mean']:+7,.0f} EUR/d | t={st_off['t']:+5.2f} | "
                  f"tot={st_off['tot']/1e3:+6.1f}k | ex5={st_off['ex5']/1e3:+6.1f}k | signs={st_off['signs_5']} ({mstr})")
    return NH_df


def main():
    recs_all, H_all, _ = common.load_data()
    chk = pd.read_csv(OUT / "check_rebuild.csv")
    chk["exact"] = chk["same_side"] & (chk["max_px_err"] < 0.02) & (chk["mw_err"] < 0.01)
    chk_idx = pd.to_datetime(chk["day"]).dt.tz_localize("UTC") + pd.to_timedelta(chk["hour"], "h")
    chk_s = pd.Series(chk["exact"].to_numpy(), index=chk_idx)
    H_all["exact"] = chk_s.reindex(H_all.index).fillna(False).to_numpy()

    # 0. Sanity check: In-sample reproduction (2025-07-31..2026-04-25)
    is_mask = (H_all["day"] >= "2025-07-31") & (H_all["day"] <= "2026-04-25")
    recs_is = [r for r, m in zip(recs_all, is_mask) if m]
    H_is = H_all[is_mask].copy()
    n_is60, pb_is60 = common.reclear_book(recs_is, common.standard_book_fn(H_is["s_final"], 60.0))
    p_is60 = pd.Series(common.pnl_hourly(H_is, n_is60, pb_is60, k=0.0195, gamma=0.0), index=H_is.index)
    st_is60 = common.daily_stats(p_is60)
    print(f"[Sanity IS 2025-07-31..2026-04-25] n_d={st_is60['n']} Q60 baseline={st_is60['mean']:+,.0f} EUR/d (t={st_is60['t']:+.2f}, tot={st_is60['tot']/1e3:+,.0f}k)")

    # 1. Slice HOLDOUT ONLY: 2026-04-26..2026-08-25
    oos_mask = (H_all["day"] >= HOLDOUT_START) & (H_all["day"] <= HOLDOUT_END)
    recs = [r for r, m in zip(recs_all, oos_mask) if m]
    H = H_all[oos_mask].copy()
    print(f"\n[HOLDOUT {HOLDOUT_START}..{HOLDOUT_END}] n_h={len(H)}, n_d={H.day.nunique()}, rebuild-exact={H.exact.mean():.3f}")

    s_base = H["s_final"].to_numpy()
    lag1 = H["lag1"].to_numpy()
    crowd_dm1 = H["crowd_dm1"].to_numpy()
    crowd_h = H["crowd"].fillna(0.0).to_numpy()
    is_wknd = H["is_wknd"].to_numpy()
    eve_mask = H["hour"].isin(range(19, 24)).to_numpy()
    agree = np.isfinite(crowd_dm1) & (np.sign(crowd_dm1) == np.sign(s_base)) & (crowd_dm1 != 0)
    disagree = np.isfinite(crowd_dm1) & (np.sign(crowd_dm1) != np.sign(s_base)) & (crowd_dm1 != 0)
    print(f"  Holdout shares: wknd={is_wknd.mean():.3f}, eve19-23={eve_mask.mean():.3f}, "
          f"crowd_dm1_agree={agree.mean():.3f}, disagree={disagree.mean():.3f}, nan={np.isnan(crowd_dm1).mean():.3f}")

    # Book builders (exact frozen parameters)
    def fn_beta(cap: float, beta: float):
        def _fn(j, r):
            s = float(s_base[j])
            if not np.isfinite(s) or s == 0.0:
                return []
            q = min(cap, beta * abs(s) / (2.0 * v2.K_REAL))
            off = rs.WEAK_OFF if abs(s) < 13.0 else rs.OFF
            return rs._tranches(s, float(r["d"]), q * 0.5, 5, LO, HI, off) + rs._tranches(s, float(r["d"]), q * 0.5, 5, LO, HI, 0.0)
        return _fn

    def fn_4A3(q_dis: float, q_ag: float):
        def _fn(j, r):
            if eve_mask[j]:
                return []
            s = float(s_base[j])
            if not np.isfinite(s) or s == 0.0:
                return []
            cap = q_dis if disagree[j] else q_ag
            return rs.ladder(s, float(r["d"]), cap, 10, LO, HI)
        return _fn

    def fn_b3s_eve(cap: float):
        def _fn(j, r):
            if eve_mask[j]:
                return []
            s = float(s_base[j])
            if not np.isfinite(s) or s == 0.0:
                return []
            if agree[j]:
                return rs.ladder(s * 0.5, float(r["d"]), cap, 10, LO, HI)
            return rs.ladder(s, float(r["d"]), cap, 10, LO, HI)
        return _fn

    # Baseline Q60
    n_b60, pb_b60 = common.reclear_book(recs, common.standard_book_fn(s_base, 60.0))
    p_b60_g = {gn: pd.Series(common.pnl_hourly(H, n_b60, pb_b60, k=0.0195, gamma=g), index=H.index) for gn, g in common.GAMMAS.items()}
    p_b60_k = {k: pd.Series(common.pnl_hourly(H, n_b60, pb_b60, k=k, gamma=0.0), index=H.index) for k in common.KS}
    # R2V6 crowd scaling: real - K*(n - na) - (m-1)*0.029*crowd
    def pnl_r2v6(n_v, pb_v, m=1):
        return pd.Series(n_v * (H["real"].to_numpy() - 0.0195 * (n_v - H["net_act"].to_numpy()) - (m - 1) * 0.029 * crowd_h - pb_v), index=H.index)
    p_b60_m = {m: pnl_r2v6(n_b60, pb_b60, m=m) for m in (1, 2, 3)}

    st_b60 = oos_daily_stats(p_b60_g["x1 (g0)"])
    mstr_b = " / ".join(f"{m[5:]}:{st_b60['mmeans'][m]:+,.0f}" for m in MONTHS)
    print(f"\n[HOLDOUT BASELINE Q60] {st_b60['mean']:+,.0f} EUR/d | t={st_b60['t']:+.2f} | tot={st_b60['tot']/1e3:+,.1f}k | "
          f"ex5={st_b60['ex5']/1e3:+,.1f}k | mean|MW|={np.abs(n_b60).mean():.1f} | {mstr_b}")
    for gn in ("x2 (g.31)", "x3 (g.42)", "x3lin (g.62)"):
        st_g = oos_daily_stats(p_b60_g[gn])
        print(f"  Baseline Q60 {gn:12s}: {st_g['mean']:+,.0f} EUR/d (t={st_g['t']:+.2f})")

    # Pre-registered candidates
    candidates = [
        ("a. wknd_all lag1 HALF (Q60)", "Q60 (60 & 180)", common.standard_book_fn(np.where(is_wknd, s_base - 0.5 * lag1, s_base), 60.0), +1),
        ("b. 4A3: Q120 dis / Q40 ag + cut 19-23", "180 cap vs Q60", fn_4A3(120.0, 40.0), +1),
        ("b'. 4A3 clipped to 60 cap (Q60/Q40 + cut 19-23)", "60 cap vs Q60", fn_4A3(60.0, 40.0), +1),
        ("c. cap 180 beta=0.10 (R2V6)", "180 cap vs Q60", fn_beta(180.0, 0.10), +1),
        ("c'. cap 60 beta=0.10 (plain 60 cap)", "60 cap vs Q60", fn_beta(60.0, 0.10), +1),
        ("d. b3_s + cut 19-23 (Q60)", "Q60 (60 & 180)", fn_b3s_eve(60.0), +1),
        ("e. Full 180 MW vs Q60", "180 cap vs Q60", common.standard_book_fn(s_base, 180.0), +1),
    ]

    print("\n=== PRE-REGISTERED CANDIDATES ON HOLDOUT (2026-04-26..2026-08-25, n=95d, K=0.0195) ===")
    results = []
    exact_mask = H["exact"].to_numpy()
    d24_mask = (H["day"] <= "2026-08-24").to_numpy()

    for name, regime, fn, is_sign in candidates:
        n_v, pb_v = common.reclear_book(recs, fn)
        dh_x1 = pd.Series(common.pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.0), index=H.index) - p_b60_g["x1 (g0)"]
        st1 = oos_daily_stats(dh_x1)
        st_ex = oos_daily_stats(dh_x1[exact_mask])
        st_24 = oos_daily_stats(dh_x1[d24_mask])

        st_klo = oos_daily_stats(pd.Series(common.pnl_hourly(H, n_v, pb_v, k=0.0087, gamma=0.0), index=H.index) - p_b60_k[0.0087])
        st_khi = oos_daily_stats(pd.Series(common.pnl_hourly(H, n_v, pb_v, k=0.028, gamma=0.0), index=H.index) - p_b60_k[0.028])

        st_g31 = oos_daily_stats(pd.Series(common.pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.31), index=H.index) - p_b60_g["x2 (g.31)"])
        st_g42 = oos_daily_stats(pd.Series(common.pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.42), index=H.index) - p_b60_g["x3 (g.42)"])
        st_g62 = oos_daily_stats(pd.Series(common.pnl_hourly(H, n_v, pb_v, k=0.0195, gamma=0.62), index=H.index) - p_b60_g["x3lin (g.62)"])

        st_m2 = oos_daily_stats(pnl_r2v6(n_v, pb_v, m=2) - p_b60_m[2])
        st_m3 = oos_daily_stats(pnl_r2v6(n_v, pb_v, m=3) - p_b60_m[3])

        mean_mw = float(np.abs(n_v).mean())
        mstr = " / ".join(f"{m[5:]}:{st1['mmeans'][m]:+,.0f}" for m in MONTHS)
        print(f"\n--- {name} [{regime}] (mean|MW|={mean_mw:.1f}) ---")
        print(f"  x1 (g0)    : {st1['mean']:+7,.0f} EUR/d | NW t={st1['t']:+5.2f} | tot={st1['tot']/1e3:+6.1f}k | ex5={st1['ex5']/1e3:+6.1f}k | "
              f"pos={st1['pos_all']:.2f} ({st1['pos_nz']:.2f} on {st1['nz_days']}d) | signs(5/4)={st1['signs_5']}/{st1['signs_4']}")
        print(f"  Monthly    : {mstr}")
        print(f"  Exact-only : {st_ex['mean']:+7,.0f} EUR/d | NW t={st_ex['t']:+5.2f} | ex5={st_ex['ex5']/1e3:+6.1f}k (n={st_ex['n']}d)")
        print(f"  End 08-24  : {st_24['mean']:+7,.0f} EUR/d | NW t={st_24['t']:+5.2f} | ex5={st_24['ex5']/1e3:+6.1f}k (n={st_24['n']}d)")
        print(f"  K=.0087/.028: t={st_klo['t']:+.2f} / {st_khi['t']:+.2f}")
        print(f"  Crowd (g*S): x2(g.31) {st_g31['mean']:+,.0f} (t={st_g31['t']:+.2f}, ex5={st_g31['ex5']/1e3:+.1f}k) | "
              f"x3(g.42) {st_g42['mean']:+,.0f} (t={st_g42['t']:+.2f}, ex5={st_g42['ex5']/1e3:+.1f}k) | "
              f"x3lin(g.62) {st_g62['mean']:+,.0f} (t={st_g62['t']:+.2f})")
        print(f"  Crowd (.029c): x2 {st_m2['mean']:+,.0f} (t={st_m2['t']:+.2f}, ex5={st_m2['ex5']/1e3:+.1f}k) | "
              f"x3 {st_m3['mean']:+,.0f} (t={st_m3['t']:+.2f}, ex5={st_m3['ex5']/1e3:+.1f}k)")

        results.append(dict(
            name=name, regime=regime, mean_mw=mean_mw,
            mean=st1["mean"], t=st1["t"], tot=st1["tot"], ex5=st1["ex5"],
            signs_5=st1["signs_5"], signs_4=st1["signs_4"],
            ex_only_mean=st_ex["mean"], ex_only_t=st_ex["t"], ex_only_ex5=st_ex["ex5"],
            g31_mean=st_g31["mean"], g31_t=st_g31["t"], g31_ex5=st_g31["ex5"],
            g42_mean=st_g42["mean"], g42_t=st_g42["t"], g42_ex5=st_g42["ex5"],
            m2_mean=st_m2["mean"], m2_t=st_m2["t"], m3_mean=st_m3["mean"], m3_t=st_m3["t"],
        ))
    pd.DataFrame(results).to_csv(SCRATCH / "oos_candidates.csv", index=False)

    # 2e. Night 00-05 UTC filter check on holdout
    sh = pd.read_parquet(OUT / "shat_full.parquet").set_index("delivery_utc")
    eval_night_holdout(sh)

    # 3. EDGE HEALTH CHECK
    print("\n=== STEP 3: EDGE HEALTH CHECK (06-23 UTC) ===")
    sh6 = sh[sh.index.hour >= 6].dropna(subset=["s_final", "spread"]).copy()
    sh6["ym"] = sh6["day"].str.slice(0, 7)
    sh6["edge"] = np.sign(sh6["s_final"]) * sh6["spread"]

    for lbl, sub in [
        ("IS  (2025-07-31..2026-04-25, all cal days)", sh6[(sh6.day >= "2025-07-31") & (sh6.day <= "2026-04-25")]),
        ("OOS (2026-04-26..2026-08-25, all 122 cal d)", sh6[(sh6.day >= HOLDOUT_START) & (sh6.day <= HOLDOUT_END)]),
        ("OOS (hours_base 95 days)", H.assign(edge=np.sign(H.s_final) * H.spread)),
    ]:
        c = np.corrcoef(sub["s_final"], sub["spread"])[0, 1]
        print(f"  {lbl:44s}: n_h={len(sub):4d} n_d={sub.day.nunique():3d} | corr={c:+.3f} | mean_edge={sub.edge.mean():+.2f} EUR/MWh")

    oos_sh6 = sh6[(sh6.day >= HOLDOUT_START) & (sh6.day <= HOLDOUT_END)].copy()
    oos_sh6["b5"] = pd.cut(oos_sh6["s_final"].abs(), [0, 5, 10, 13, 25, 1e9], right=False, labels=["<5", "5-10", "10-13", "13-25", "25+"])
    oos_sh6["b4"] = pd.cut(oos_sh6["s_final"].abs(), [0, 5, 15, 30, 1e9], right=False, labels=["<5", "5-15", "15-30", "30+"])

    print("\n  By month (all 122 calendar days with feeds, 06-23 UTC):")
    for m in MONTHS:
        g = oos_sh6[oos_sh6["ym"] == m]
        c = np.corrcoef(g["s_final"], g["spread"])[0, 1]
        b_edges = g.groupby("b4", observed=False)["edge"].mean()
        b_str = " | ".join(f"{k}:{b_edges.get(k, np.nan):+5.1f}" for k in ["<5", "5-15", "15-30", "30+"])
        print(f"    {m} (n_d={g.day.nunique():2d}, n_h={len(g):3d}): corr={c:+.3f} | mean_edge={g.edge.mean():+5.2f} | {b_str}")

    print("\n  Holdout edge by |S_hat| bucket (check.py 5-bucket & N1 4-bucket, 06-23 UTC, all 122d):")
    for col in ["b5", "b4"]:
        tb = oos_sh6.groupby(col, observed=False).agg(n=("edge", "size"), edge=("edge", "mean"),
                                                      hit=("edge", lambda x: (x > 0).mean()))
        print(tb.round(2).to_string())

    # Also by month on hours_base (95 days)
    print("\n  By month on hours_base (95 days, 06-23 UTC):")
    H["ym"] = H["day"].str.slice(0, 7)
    H["edge"] = np.sign(H["s_final"]) * H["spread"]
    for m in MONTHS:
        g = H[H["ym"] == m]
        c = np.corrcoef(g["s_final"], g["spread"])[0, 1]
        print(f"    {m} (n_d={g.day.nunique():2d}, n_h={len(g):3d}): corr={c:+.3f} | mean_edge={g.edge.mean():+5.2f}")

    # Rolling 15-day corr analysis across ALL of R2 (2025-07-31..2026-08-25)
    r2_sh6 = sh6[(sh6.day >= "2025-07-31") & (sh6.day <= HOLDOUT_END)].copy()
    r2_days = sorted(r2_sh6.day.unique())
    roll15 = []
    for i in range(14, len(r2_days)):
        w = r2_days[i - 14:i + 1]
        g = r2_sh6[r2_sh6.day.isin(w)]
        roll15.append((w[-1], float(np.corrcoef(g["s_final"], g["spread"])[0, 1]), float(g["edge"].mean())))
    r15 = pd.DataFrame(roll15, columns=["end_day", "corr", "edge"])
    # Also check last 15 days ending 08-24, 08-25, 08-29 (all hours vs 06-23)
    print("\n  Last-15-day corr(S_hat, spread) diagnostics:")
    for end_d in ("2026-08-24", "2026-08-25", "2026-08-29"):
        ds = sorted(sh6[sh6.day <= end_d].day.unique())[-15:]
        g6 = sh6[sh6.day.isin(ds)]
        g24 = sh[sh.day.isin(ds)].dropna(subset=["s_final", "spread"])
        c6 = np.corrcoef(g6["s_final"], g6["spread"])[0, 1]
        c24 = np.corrcoef(g24["s_final"], g24["spread"])[0, 1]
        pct = (r15["corr"] <= c6).mean() * 100
        print(f"    15d ending {end_d} ({ds[0]}..{ds[-1]}): 06-23 corr={c6:+.3f} (edge={g6.edge.mean():+.2f}, pctile={pct:4.1f}% in R2) | 00-23 corr={c24:+.3f}")
    print(f"  Rolling 15d corr across R2 (n={len(r15)} windows, 06-23 UTC): "
          f"mean={r15['corr'].mean():+.3f}, sd={r15['corr'].std():.3f}, "
          f"min={r15['corr'].min():+.3f} ({r15.loc[r15['corr'].idxmin(), 'end_day']}), "
          f"p05={r15['corr'].quantile(0.05):+.3f}, p10={r15['corr'].quantile(0.10):+.3f}, "
          f"p50={r15['corr'].median():+.3f}, p90={r15['corr'].quantile(0.90):+.3f}, "
          f"share <= -0.16: {(r15['corr'] <= -0.16).mean()*100:.1f}%, share < 0: {(r15['corr'] < 0).mean()*100:.1f}%")

    # Day-level trend test of daily corr / daily OLS slope across R2 & OOS
    day_slopes = []
    for d, g in r2_sh6.groupby("day"):
        if len(g) >= 10 and g["s_final"].std() > 1e-6:
            c = np.corrcoef(g["s_final"], g["spread"])[0, 1]
            b_sl = np.cov(g["s_final"], g["spread"])[0, 1] / np.var(g["s_final"], ddof=1)
            day_slopes.append((d, c, b_sl, float(g["edge"].mean())))
    ds_df = pd.DataFrame(day_slopes, columns=["day", "corr", "slope", "edge"])
    ds_df["t_idx"] = np.arange(len(ds_df))
    b_tr, t_tr = ols(ds_df["corr"].to_numpy(), [ds_df["t_idx"].to_numpy()])
    b_tr_oos, t_tr_oos = ols(ds_df[ds_df.day >= HOLDOUT_START]["corr"].to_numpy(),
                             [np.arange((ds_df.day >= HOLDOUT_START).sum())])
    print(f"  Daily corr linear trend: full R2 slope={b_tr[1]*100:+.4f}/100d (t={t_tr[1]:+.2f}) | "
          f"OOS-only slope={b_tr_oos[1]*100:+.4f}/100d (t={t_tr_oos[1]:+.2f})")

    # 4. CROWD ~ S_HAT SLOPE BY MONTH
    print("\n=== STEP 4: CROWD ~ S_HAT SLOPE BY MONTH (06-23 UTC, excl. us) ===")
    cr = pd.read_parquet(OUT / "hours.parquet")
    cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
    cr6 = cr[cr.hour >= 6].copy()
    cr6["s"] = sh["s_final"].reindex(cr6.index)
    cr6 = cr6.dropna(subset=["s", "crowd", "net"])
    cr6["ym"] = cr6["day"].str.slice(0, 7)

    def crowd_report(lbl, df):
        b_c, t_c = ols(df["crowd"].to_numpy(), [df["s"].to_numpy()])
        b_n, t_n = ols(df["net"].to_numpy(), [df["s"].to_numpy()])
        gc = df.groupby("day")[["crowd", "s"]].apply(
            lambda g: ols(g.crowd.to_numpy(), [g.s.to_numpy()])[0][1] if len(g) > 3 else np.nan
        ).dropna()
        se = gc.std(ddof=1) / np.sqrt(len(gc)) if len(gc) > 1 else np.nan
        ag = (np.sign(df["crowd"]) == np.sign(df["s"])).mean()
        print(f"  {lbl:22s}: n_d={df.day.nunique():3d} n_h={len(df):4d} | per-day crowd~S={gc.mean():5.1f} +/- {se:4.1f} | "
              f"pooled crowd~S={b_c[1]:5.1f} (t={t_c[1]:5.1f}) | net~S={b_n[1]:5.1f} | sd(net)={df.net.std():4.0f} | agree={ag:.2f}")

    # Only days with has_own == True (so crowd = net - ours is clean!)
    cr6_own = cr6[cr6["has_own"]].copy()
    crowd_report("IS  (07-31..04-25)", cr6_own[(cr6_own.day >= "2025-07-31") & (cr6_own.day <= "2026-04-25")])
    crowd_report("OOS (04-26..08-25)", cr6_own[(cr6_own.day >= HOLDOUT_START) & (cr6_own.day <= HOLDOUT_END)])
    for m in MONTHS:
        g = cr6_own[(cr6_own.day >= HOLDOUT_START) & (cr6_own.day <= HOLDOUT_END) & (cr6_own.ym == m)]
        if len(g):
            crowd_report(f"  OOS {m}", g)
    # Also check hours_base (exact same 95 days)
    crowd_report("OOS hours_base (95d)", H.dropna(subset=["crowd", "net", "s"]))


if __name__ == "__main__":
    main()
