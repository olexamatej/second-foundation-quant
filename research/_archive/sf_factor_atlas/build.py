"""Hourly atlas frame: residual r = spread − Ŝ and every gate-known factor, live 2025-01..latest + 2023-05..2024-12.

Ŝ (live) = Ŝ_v2r ON + v2rb drift shift (K .5, hl 10, min 5, cap 15, on ON's own history) + thermal-nuc term
           (research/sf_r3/arms.py r3_arms.parquet to 02-07, extended by arms_ext.py to 02-25).
Ŝ (hist) = ON (= recorded v2rd Ŝ) + drift on its own history; no thermal term (archive lacks its inputs).
Factors use only information known at D−1 12:00 UTC: provider runs l17/l9/l1 (issued 19:00 D−2, 03:00, 11:00 D−1),
notices published ≤ gate, realised spreads/DA of hours < gate, D−1 team flow (released D−1 curves, live only),
commodity quotes traded ≤ gate (hist only; live caches have none). D's own DA price is NOT known at gate.
-> /tmp/sfrefit2/atlas_frame.parquet"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "research/sf60_refit2")]
from bot import backtest as bk, _v2rb_core as cb, features as F
import livedata as ld

GATE = pd.Timedelta(hours=12)


def with_drift(S, spdf):
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in sorted(S.index.floor("D").unique())}
    return S.index.floor("D").map(sh).to_numpy()


def factors(runs, notices, outlook, px, idx):
    """runs: wide `<tech>_<prov>_l<lead>`; px: hourly spread/da (all time); idx: hours to describe."""
    X = pd.DataFrame(index=idx)
    R = runs.reindex(idx)
    for t in F.TECHS:
        l1 = np.column_stack([R[f"{t}_{p}_l1"] for p in F.PROVIDERS])
        l17 = np.column_stack([R[f"{t}_{p}_l17"] for p in F.PROVIDERS])
        w = np.array(F.DA_WEIGHTS[t])
        X[f"{t}_da"] = l1 @ w
        X[f"{t}_mean"] = l1.mean(1)
        X[f"{t}_disp"] = l1.std(1)
        X[f"{t}_mean_m_da"] = X[f"{t}_mean"] - X[f"{t}_da"]
        for i, p in enumerate(F.PROVIDERS):
            X[f"{t}_f{i+1}_m_da"] = l1[:, i] - X[f"{t}_da"]
            X[f"{t}_rev_f{i+1}"] = l1[:, i] - l17[:, i]
        X[f"{t}_rev_da"] = (l1 - l17) @ w
        X[f"{t}_rev9_da"] = (l1 - np.column_stack([R[f"{t}_{p}_l9"] for p in F.PROVIDERS])) @ w
    X["netload"] = X.load_da - X.wind_da - X.solar_da
    X["netload_mean"] = X.load_mean - X.wind_mean - X.solar_mean
    X["netload_cons_m_da"] = X.netload_mean - X.netload
    day = idx.floor("D")
    X["netload_ramp"] = X.netload.groupby(day).diff().fillna(0)
    X["netload_dev_day"] = X.netload - X.netload.groupby(day).transform("mean")
    X["netload_daymean"] = X.netload.groupby(day).transform("mean")
    X["wind_share"] = X.wind_da / X.load_da
    X["solar_share"] = X.solar_da / X.load_da
    o = outlook.reindex(idx)
    X["thermal_announced"] = o.thermal_announced_mw
    X["thermal_margin"] = o.thermal_announced_mw - X.netload
    X["wind_cf"] = X.wind_da / o.wind_installed_mw
    ret, una, nuc = [], [], []
    for d in day.unique():
        h = idx[day == d]; cut = d - GATE
        ret.append(F.returning_outage_hourly(notices, h, cut))
        una.append(F.notice_unavailable_hourly(notices, h, cut))
        cur = F.notices_as_of(notices, cut); cur = cur[cur.end_utc > cut]
        nuc.append(pd.Series(sum(mw * ((s <= h) & (e <= h + pd.Timedelta(hours=1))) for s, e, mw, u in
                                 zip(cur.start_utc, cur.end_utc, cur.unavailable_mw, cur.unit_id) if str(u).startswith("NUC")) * np.ones(len(h)), index=h))
    X["returning_outage"] = pd.concat(ret).reindex(idx)
    X["notice_unavail"] = pd.concat(una).reindex(idx)
    X["returning_nuc"] = pd.concat(nuc).reindex(idx)
    # lagged market info (strictly before gate)
    sp, da = px.spread, px.da
    dd = sp.groupby(sp.index.floor("D"))
    am = sp[sp.index.hour < 12].groupby(sp[sp.index.hour < 12].index.floor("D")).mean()
    dmean = dd.mean(); dadm = da.groupby(da.index.floor("D")).mean()
    one = pd.Timedelta(days=1)
    X["lag_d1_am"] = am.reindex(day - one).to_numpy()
    X["lag_d2_mean"] = dmean.reindex(day - 2 * one).to_numpy()
    X["lag_d2_samehour"] = sp.reindex(idx - 2 * one).to_numpy()
    X["lag_d1_samehour_am"] = np.where(idx.hour < 12, sp.reindex(idx - one).to_numpy(), np.nan)
    X["lag_d7_samehour"] = sp.reindex(idx - 7 * one).to_numpy()
    X["da_d1_mean"] = dadm.reindex(day - one).to_numpy()  # D−1 DA (cleared at D−2 gate)
    X["da_d1_samehour"] = da.reindex(idx - one).to_numpy()
    X["da_d1_shape"] = X.da_d1_samehour - X.da_d1_mean
    X["hour"] = idx.hour; X["dow"] = idx.dayofweek; X["weekend"] = (idx.dayofweek >= 5).astype(int)
    X["month"] = idx.month
    X["season"] = ((idx.month % 12) // 3)  # 0 DJF 1 MAM 2 JJA 3 SON
    eu = idx.tz_convert("Europe/Berlin")
    off = np.array([t.utcoffset().total_seconds() / 3600 for t in eu])
    X["dst"] = (off == 2).astype(int)
    od = pd.Series(off, index=idx).groupby(day).agg(lambda s: s.max() != s.min())
    X["dst_switch_day"] = od.reindex(day).to_numpy().astype(int)
    return X


def live():
    X = pd.concat([pd.read_parquet("/tmp/sfrefit2/r3_arms.parquet"), pd.read_parquet("/tmp/sfrefit2/atlas_arms_ext.parquet")])
    X = X[~X.index.duplicated()].sort_index()
    L = ld.live_spreads().set_index("delivery_utc")
    spdf = L.spread.rename("spread").rename_axis("delivery_utc").reset_index()
    X["drift"] = with_drift(X.on, spdf)
    fc, nt = [], []
    for f in sorted(Path("/tmp/sfrefit2").glob("feeds_*.json")):
        d = json.loads(f.read_text()); fc += d["fc"]; nt += d["nt"]
    fc = pd.DataFrame(fc).drop_duplicates()
    for c in ("create_date_utc", "value_date_utc"): fc[c] = pd.to_datetime(fc[c], utc=True)
    nt = pd.DataFrame(nt).drop_duplicates(["event_id", "version"])
    for c in ("published_utc", "start_utc", "end_utc"): nt[c] = pd.to_datetime(nt[c], utc=True)
    runs = F.forecast_runs_hourly(fc)
    out, _, _ = ld.round_data()
    ol = pd.DataFrame(out.values()); ol.index = pd.to_datetime(ol.delivery_utc, utc=True)
    hist = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY)).set_index("delivery_utc")
    px = pd.concat([hist[["spread", "da"]], L[["spread", "da"]]]); px = px[~px.index.duplicated(keep="last")].sort_index()
    idx = X.index.intersection(L.index)
    full = idx.floor("D").value_counts(); idx = idx[idx.floor("D").isin(full[full == 24].index)].sort_values()
    Fx = factors(runs, nt, ol, px, idx)
    flow = {}
    for f in sorted((ROOT / "research/live_impact/cache").glob("flow_*.json")):
        flow.update({pd.Timestamp(k): v for k, v in json.loads(f.read_text()).items()})
    fl = pd.Series(flow).sort_index()
    Fx["flow_d1_mean"] = fl.groupby(fl.index.floor("D")).mean().reindex(idx.floor("D") - pd.Timedelta(days=1)).to_numpy()
    Fx["flow_d1_samehour"] = fl.reindex(idx - pd.Timedelta(days=1)).to_numpy()
    Fx["S_imb"] = X.off.reindex(idx); Fx["S_lag1"] = (X.on - X.off).reindex(idx)
    Fx["S_drift"] = X.drift.reindex(idx); Fx["S_th"] = X.th.reindex(idx)
    Fx["S"] = Fx.S_imb + Fx.S_lag1 + Fx.S_drift + Fx.S_th
    Fx["spread"] = L.spread.reindex(idx); Fx["set"] = "live"
    return Fx


def history():
    A = pd.read_parquet("/tmp/sfrefit2/r3_arch_all.parquet").set_index("delivery_utc")
    hd = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(hd); px = prices.set_index("delivery_utc")[["spread", "da"]]
    spdf = prices.loc[prices.spread.notna(), ["delivery_utc", "spread"]].reset_index(drop=True)
    A["drift"] = with_drift(A.on, spdf)
    runs = F.forecast_runs_hourly(F.load_category(hd, "forecasts"))
    nt = F.load_category(hd, "thermal_notices")
    ol = F.load_category(hd, "outlook_hourly").set_index("delivery_utc")
    idx = A.index.intersection(px.spread.dropna().index)
    Fx = factors(runs, nt, ol, px, idx)
    com = F.commodity_daily(F.load_category(hd, "commodity_quotes"))
    for c in com.columns:
        Fx[c] = com[c].reindex(idx.floor("D")).to_numpy()
    Fx["S_imb"] = A.off.reindex(idx); Fx["S_lag1"] = (A.on - A.off).reindex(idx)
    Fx["S_drift"] = A.drift.reindex(idx); Fx["S_th"] = 0.0
    Fx["S"] = Fx.S_imb + Fx.S_lag1 + Fx.S_drift
    Fx["spread"] = px.spread.reindex(idx); Fx["set"] = "hist"
    return Fx


if __name__ == "__main__":
    D = pd.concat([history(), live()])
    D["r"] = D.spread - D.S
    D.to_parquet("/tmp/sfrefit2/atlas_frame.parquet")
    for s, g in D.groupby("set"):
        print(s, len(g), g.index.min(), g.index.max(), "corr(S,spread) %.4f  r sd %.1f" % (np.corrcoef(g.S, g.spread)[0, 1], g.r.std()))
    print(D.isna().mean().sort_values().tail(12).round(3).to_string())
