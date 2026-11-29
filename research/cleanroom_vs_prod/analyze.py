"""Piece-by-piece comparison, clean room vs production v2rs, on identical hours (light pandas/numpy only).

Usage: python analyze.py <cleanroom_dir> <repo_root>   (writes out/*.csv, out/results.md)
Inputs: out/prod_extras1.parquet (primary), out/prod_extras0.parquet (sensitivity), cleanroom oos parquets, R2 official files.
"""
from __future__ import annotations
import gzip, json, sys
from pathlib import Path
import numpy as np, pandas as pd

CR, REPO = Path(sys.argv[1]), Path(sys.argv[2])
OUT = REPO / "research/cleanroom_vs_prod/out"
LAGS = 7
START, STOP = "2025-10-01", "2026-08-27"


def nw_t(x: np.ndarray, lags: int = LAGS) -> float:
    x = np.asarray(x, float); n = len(x); e = x - x.mean()
    v = e @ e / n
    for k in range(1, lags + 1):
        v += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else np.nan


def paired(diff_hourly: pd.Series, day: pd.Series, higher_better: bool, agg: str = "mean") -> dict:
    """diff = cr - prod per hour. Daily-aggregate, NW t(7), months cr better/worse, mean w/o best 5 cr days."""
    d = diff_hourly.groupby(day.values).agg(agg).sort_index()
    sgn = 1.0 if higher_better else -1.0           # sgn*d > 0 means clean room better
    m = d.mean(); t = nw_t(d.values)
    mon = d.groupby(d.index.str[:7]).mean() * sgn
    best = (d * sgn).sort_values(ascending=False).index[:5]
    ex5 = d.drop(best)
    return dict(mean_diff=m, t=t, months_cr_better=int((mon > 0).sum()), months_cr_worse=int((mon < 0).sum()),
                mean_ex_best5=float(ex5.mean()), t_ex_best5=nw_t(ex5.values), n_days=len(d))


def winner(t: float, mean_diff: float, higher_better: bool) -> str:
    if not np.isfinite(t) or abs(t) < 2:
        return "tie"
    return "clean room" if (mean_diff > 0) == higher_better else "production"


def corr(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return float(np.corrcoef(a, b)[0, 1])


# ---------------------------------------------------------------- load
hr = pd.read_parquet(CR / "data/r2/hourly.parquet")
hr["delivery_utc"] = pd.to_datetime(hr["delivery_utc"], utc=True)
base = pd.read_parquet(CR / "components/integrated/oos_base.parquet")
base["delivery_utc"] = pd.to_datetime(base["delivery_utc"], utc=True)
da_cr = pd.read_parquet(CR / "components/market_da/oos_predictions.parquet")
print("market_da variants", da_cr.variant.unique())
da_cr = da_cr[da_cr.variant == "STRUCT"].copy()
da_cr["delivery_utc"] = pd.to_datetime(da_cr["delivery_utc"], utc=True)
nuc = pd.read_parquet(CR / "components/thermal_nuclear/final_oos.parquet")
nuc["delivery_utc"] = pd.to_datetime(nuc["delivery_utc"], utc=True)
fos = pd.read_parquet(CR / "components/thermal_fossil/oos_availability.parquet")
fos["delivery_utc"] = pd.to_datetime(fos["delivery_utc"], utc=True)


def load_prod(p):
    d = pd.read_parquet(p)
    d["delivery_utc"] = pd.to_datetime(d["delivery_utc"], utc=True)
    return d


prods = {"p1": load_prod(OUT / "prod_extras1.parquet"), "p0": load_prod(OUT / "prod_extras0.parquet")}

# team receipts (official): hourly net position and pnl
official = REPO / "data/market_index/r2-official-20260828"
pos_rows = []
for f in sorted(official.glob("20*.json.gz")):
    d = json.loads(gzip.decompress(f.read_bytes()))
    day = d["brief"]["delivery_day"]
    pos = {pd.Timestamp(t): 0.0 for t in d["brief"]["products"]}
    pnl = dict.fromkeys(pos, 0.0)
    if d.get("book") and d["book"].get("orders"):
        for o in d["book"]["orders"]:
            k = pd.Timestamp(o["delivery_utc"]); pos[k] += (1 if o["side"] == "buy" else -1) * abs(o["energy_mwh"]); pnl[k] += o["pnl_eur"]
        src = "book"
    else:
        for r in d["receipts"]:
            k = pd.Timestamp(r["delivery_start"]); pos[k] += r["net_energy_mwh"]; pnl[k] += r["pnl_eur"]
        src = "receipts"
    for k in pos:
        pos_rows.append({"delivery_utc": k, "team_mwh": pos[k], "team_pnl": pnl[k], "team_src": src})
team = pd.DataFrame(pos_rows)

df = base.merge(hr[["delivery_utc", "solar_mw", "wind_mw", "demand_mw", "thermal_available_mw", "thermal_announced_mw",
                    "solar_installed_mw", "wind_installed_mw", "day_ahead_price_eur_mwh", "spread_eur_mwh"]], on="delivery_utc", how="left")
df = df[(df.day >= START) & (df.day <= STOP)].reset_index(drop=True)
assert len(df) == 7944 and df.day.nunique() == 331, (len(df), df.day.nunique())
assert np.allclose(df.spread, df.spread_eur_mwh) and np.allclose(df.da, df.day_ahead_price_eur_mwh)
df = df.merge(team, on="delivery_utc", how="left")
day = df["day"]
res_rows = []   # summary table rows
detail = []     # detailed metric rows


def add_summary(piece, prod_metric, cr_metric, delta_pct, pr, hb, label=""):
    res_rows.append(dict(piece=piece, prod_metric=prod_metric, cr_metric=cr_metric, delta_pct=delta_pct,
                         t=pr["t"], months_cr_better_worse=f"{pr['months_cr_better']}/{pr['months_cr_worse']}",
                         mean_diff_ex_best5=pr["mean_ex_best5"], t_ex_best5=pr["t_ex_best5"], winner=winner(pr["t"], pr["mean_diff"], hb)))


def level_block(P, tech, tag):
    """tech in solar/wind/demand. Returns detail rows; P is a prod frame merged on df."""
    real = df[{"solar": "solar_mw", "wind": "wind_mw", "demand": "demand_mw"}[tech]].to_numpy()
    k = {"solar": "S", "wind": "W", "demand": "D"}[tech]
    cap = {"solar": df.solar_installed_mw.mean(), "wind": df.wind_installed_mw.mean(), "demand": real.mean()}[tech]
    ptech = {"solar": "solar", "wind": "wind", "demand": "load"}[tech]
    cr_surp_real = df[f"r{k}"].to_numpy() * 1000.0       # realised - clean-room blend
    cr_blend = real - cr_surp_real
    cr_pred_s = df[f"z{k}"].to_numpy() * 1000.0
    cr_level = cr_blend + cr_pred_s
    pr_view = P[f"{ptech}_da"].to_numpy()
    pr_pred_s = P[f"e_{ptech}"].to_numpy() * 1000.0
    pr_level = pr_view + pr_pred_s
    ref = P[f"{ptech}_eq"].to_numpy()
    out = {}
    for nm, lv in (("prod", pr_level), ("cr", cr_level)):
        e = lv - real
        out[nm] = dict(mae=np.abs(e).mean(), rmse=np.sqrt((e ** 2).mean()), mae_pct=np.abs(e).mean() / cap * 100)
    # own-blend baselines (no surprise model)
    for nm, bl in (("prod_blend", pr_view), ("cr_blend", cr_blend), ("equal_ref", ref)):
        e = bl - real
        out[nm] = dict(mae=np.abs(e).mean(), rmse=np.sqrt((e ** 2).mean()), mae_pct=np.abs(e).mean() / cap * 100)
    surp = {
        "own": dict(prod=corr(pr_pred_s, real - pr_view), cr=corr(cr_pred_s, cr_surp_real)),
        "common": dict(prod=corr(pr_level - ref, real - ref), cr=corr(cr_level - ref, real - ref)),
    }
    ae_p = pd.Series(np.abs(pr_level - real)); ae_c = pd.Series(np.abs(cr_level - real))
    se_p = (pr_level - real) ** 2; se_c = (cr_level - real) ** 2
    pr_abs = paired(ae_c - ae_p, day, False)
    pr_sq = paired(pd.Series(se_c - se_p), day, False)
    # surprise vs common reference: loss = abs error of (level - ref) vs (real-ref) == same as level error -> identical; report corr only
    return out, surp, pr_abs, pr_sq, dict(real=real, pr_level=pr_level, cr_level=cr_level, cap=cap, ref=ref,
                                         pr_pred_s=pr_pred_s, cr_pred_s=cr_pred_s, cr_blend=cr_blend, pr_view=pr_view)


md = []
P = prods["p1"].set_index("delivery_utc").reindex(df.delivery_utc).reset_index()
P0 = prods["p0"].set_index("delivery_utc").reindex(df.delivery_utc).reset_index()
assert P.s_final.notna().all()

# ---------------- 1. levels
level_cache = {}
for tech, label in (("solar", "Solar"), ("wind", "Wind"), ("demand", "Demand")):
    out, surp, pa, ps, aux = level_block(P, tech, "p1")
    out0, surp0, pa0, ps0, _ = level_block(P0, tech, "p0")
    level_cache[tech] = aux
    unit = "% of installed" if tech != "demand" else "% of mean demand"
    detail.append(dict(piece=label, **{f"{m}_{k}": v for m, d in out.items() for k, v in d.items()},
                       corr_surprise_own_prod=surp["own"]["prod"], corr_surprise_own_cr=surp["own"]["cr"],
                       corr_surprise_common_prod=surp["common"]["prod"], corr_surprise_common_cr=surp["common"]["cr"],
                       corr_surprise_own_prod_noextras=surp0["own"]["prod"], prod_noextras_mae=out0["prod"]["mae"],
                       t_abs=pa["t"], months_abs=f"{pa['months_cr_better']}/{pa['months_cr_worse']}", ex5_abs=pa["mean_ex_best5"],
                       t_sq=ps["t"], months_sq=f"{ps['months_cr_better']}/{ps['months_cr_worse']}", t_sq_ex5=ps["t_ex_best5"],
                       cap_mw=aux["cap"]))
    add_summary(f"{label} level MAE (MW; % of {'installed' if tech!='demand' else 'mean demand'})",
                f"{out['prod']['mae']:.0f} ({out['prod']['mae_pct']:.2f}%)", f"{out['cr']['mae']:.0f} ({out['cr']['mae_pct']:.2f}%)",
                100 * (out['cr']['mae'] / out['prod']['mae'] - 1), pa, False)
    # surprise corr piece: paired on daily product of z*r? use hourly squared error of surprise vs common ref (equal to level sq error): report separately
    # paired test on correlation proxy: daily mean of (pred_surprise_common * realised_surprise_common) -- covariance difference
    cv_p = (aux["pr_level"] - aux["ref"]) * (aux["real"] - aux["ref"]); cv_c = (aux["cr_level"] - aux["ref"]) * (aux["real"] - aux["ref"])
    pc = paired(pd.Series(cv_c - cv_p), day, True)
    add_summary(f"{label} surprise corr vs common ref (equal-weight blend)", f"{surp['common']['prod']:.3f}", f"{surp['common']['cr']:.3f}",
                100 * (surp['common']['cr'] / surp['common']['prod'] - 1), pc, True)

# ---------------- 2. thermal
real_short = (df.thermal_available_mw - df.thermal_announced_mw).to_numpy()
pr_short = P.e_thermal.to_numpy() * 1000.0
nuc_i = nuc.set_index("delivery_utc").reindex(df.delivery_utc); fos_i = fos.set_index("delivery_utc").reindex(df.delivery_utc)
cr_short_nuc = nuc_i["nuclear_surprise_pred_mw"].to_numpy()
cr_total = nuc_i["nuclear_avail_pred_mw"].to_numpy() + fos_i["fossil_pred"].to_numpy() - df.thermal_announced_mw.to_numpy()
cr_short_T = cr_total
sdz = df["zT"].to_numpy() * 1000.0
th = {}
for nm, v in (("prod_e_thermal", pr_short), ("cr_nuclear_only", cr_short_nuc), ("cr_total_fossil+nuclear", cr_short_T), ("cr_zT_expected_min0", sdz), ("zero", np.zeros_like(pr_short))):
    e = v - real_short
    th[nm] = dict(mae=np.abs(e).mean(), rmse=np.sqrt((e ** 2).mean()), corr=corr(v, real_short) if v.std() > 0 else np.nan)
pth = paired(pd.Series(np.abs(cr_short_T - real_short) - np.abs(pr_short - real_short)), day, False)
pth_sq = paired(pd.Series((cr_short_T - real_short) ** 2 - (pr_short - real_short) ** 2), day, False)
pth_n = paired(pd.Series(np.abs(cr_short_nuc - real_short) - np.abs(pr_short - real_short)), day, False)
detail.append(dict(piece="Thermal", **{f"{k}_{m}": v for k, d in th.items() for m, v in d.items()},
                   t_abs_total=pth["t"], t_sq_total=pth_sq["t"], months_abs_total=f"{pth['months_cr_better']}/{pth['months_cr_worse']}",
                   t_abs_nuc=pth_n["t"], months_abs_nuc=f"{pth_n['months_cr_better']}/{pth_n['months_cr_worse']}"))
add_summary("Thermal shortfall MAE (MW; realised-announced), clean room = nuclear+fossil total", f"{th['prod_e_thermal']['mae']:.0f}", f"{th['cr_total_fossil+nuclear']['mae']:.0f}",
            100 * (th['cr_total_fossil+nuclear']['mae'] / th['prod_e_thermal']['mae'] - 1), pth, False)
add_summary("Thermal shortfall corr(pred, realised)", f"{th['prod_e_thermal']['corr']:.3f}", f"{th['cr_total_fossil+nuclear']['corr']:.3f}",
            100 * (th['cr_total_fossil+nuclear']['corr'] / th['prod_e_thermal']['corr'] - 1),
            paired(pd.Series((cr_short_T - real_short) ** 2 - (pr_short - real_short) ** 2), day, False), False)

# ---------------- 3. DA price
dap = da_cr.drop_duplicates("delivery_utc").set_index("delivery_utc").reindex(df.delivery_utc)
da_real = df.da.to_numpy()
assert np.allclose(dap["y"].to_numpy(), da_real, atol=1e-6, equal_nan=False), "market_da y != DA"
da_cr_pred = dap["da_price_pred"].to_numpy()
pr_d = P.d_hat.to_numpy(); pr_db = pr_d + P.dbias.fillna(0).to_numpy()
mean_abs_da = np.abs(da_real).mean()
dd = {}
for nm, v in (("prod_dhat", pr_d), ("prod_dhat_plus_bias", pr_db), ("prod_dhat_noextras", P0.d_hat.to_numpy()), ("cr_market_da", da_cr_pred)):
    e = v - da_real
    dd[nm] = dict(mae=np.abs(e).mean(), rmse=np.sqrt((e ** 2).mean()), mae_pct=np.abs(e).mean() / mean_abs_da * 100, bias=e.mean())
pda = paired(pd.Series(np.abs(da_cr_pred - da_real) - np.abs(pr_d - da_real)), day, False)
pda_sq = paired(pd.Series((da_cr_pred - da_real) ** 2 - (pr_d - da_real) ** 2), day, False)
pda_b = paired(pd.Series(np.abs(da_cr_pred - da_real) - np.abs(pr_db - da_real)), day, False)
detail.append(dict(piece="DA price", **{f"{k}_{m}": v for k, d in dd.items() for m, v in d.items()}, t_abs=pda["t"], t_sq=pda_sq["t"],
                   months_abs=f"{pda['months_cr_better']}/{pda['months_cr_worse']}", t_abs_vs_prod_plus_bias=pda_b["t"], mean_abs_da=mean_abs_da))
add_summary("DA price MAE (EUR/MWh; % of mean |DA|)", f"{dd['prod_dhat']['mae']:.2f} ({dd['prod_dhat']['mae_pct']:.1f}%)",
            f"{dd['cr_market_da']['mae']:.2f} ({dd['cr_market_da']['mae_pct']:.1f}%)", 100 * (dd['cr_market_da']['mae'] / dd['prod_dhat']['mae'] - 1), pda, False)
add_summary("DA price RMSE (EUR/MWh)", f"{dd['prod_dhat']['rmse']:.2f}", f"{dd['cr_market_da']['rmse']:.2f}",
            100 * (dd['cr_market_da']['rmse'] / dd['prod_dhat']['rmse'] - 1), pda_sq, False)

# ---------------- 4. spread
sp = df.spread.to_numpy()
cands = {"prod_S_final(after drift)": P.s_final.to_numpy(), "prod_S_noshift": P.s_final_noshift.to_numpy(), "prod_s_struct": P.s_struct.to_numpy(),
         "prod_S_final_noextras": P0.s_final.to_numpy(), "cr_spread_a": df.spread_a.to_numpy(), "cr_spread_b": df.spread_b.to_numpy(),
         "blend50_prodS+cr_a": 0.5 * (P.s_final.to_numpy() + df.spread_a.to_numpy())}
mse0 = (sp ** 2)
K_PROD, K_CR_DA = 0.0195, 0.00616
sd = {}
def pnl60_sign(s, cap=60): return cap * np.sign(s) * sp
def pnl_size(s, K, cap): return np.minimum(cap, np.abs(s) / (2 * K)) * np.sign(s) * sp
pnl_cache = {}
for nm, s in cands.items():
    se = (s - sp) ** 2
    own_k = K_PROD if nm.startswith("prod") else K_CR_DA
    if nm.startswith("blend"): own_k = K_PROD
    pnl_cache[nm] = dict(sign60=pnl60_sign(s), sign180=pnl60_sign(s, 180), own60=pnl_size(s, own_k, 60), own180=pnl_size(s, own_k, 180),
                         k0195_60=pnl_size(s, K_PROD, 60), k0195_180=pnl_size(s, K_PROD, 180))
    sd[nm] = dict(mse=se.mean(), mse0=mse0.mean(), skill_pct=100 * (1 - se.mean() / mse0.mean()), corr=corr(s, sp),
                  sign_hit=float((np.sign(s) == np.sign(sp))[s != 0].mean()),
                  pnl_sign60=pnl_cache[nm]["sign60"].sum() / 331 / 1, pnl_sign180=pnl_cache[nm]["sign180"].sum() / 331,
                  pnl_own60=pnl_cache[nm]["own60"].sum() / 331, pnl_own180=pnl_cache[nm]["own180"].sum() / 331,
                  pnl_K0195_60=pnl_cache[nm]["k0195_60"].sum() / 331, pnl_K0195_180=pnl_cache[nm]["k0195_180"].sum() / 331)
# vs forecast 0 paired
for nm, s in cands.items():
    p0 = paired(pd.Series(mse0 - (s - sp) ** 2), day, True)
    sd[nm].update(t_vs0=p0["t"], months_vs0=f"{p0['months_cr_better']}/{p0['months_cr_worse']}")
    pp = paired(pd.Series(pnl_cache[nm]["sign60"]), day, True, "sum")
    sd[nm].update(t_pnl_sign60=pp["t"], months_pos_neg_sign60=f"{pp['months_cr_better']}/{pp['months_cr_worse']}", ex5_pnl_sign60=pp["mean_ex_best5"])
pd.DataFrame(sd).T.to_csv(OUT / "spread_metrics.csv")

def hh(a, b, key, higher_better, agg="sum"):
    return paired(pd.Series(pnl_cache[a][key] - pnl_cache[b][key]), day, higher_better, agg)
S_P, S_C, S_B = "prod_S_final(after drift)", "cr_spread_a", "blend50_prodS+cr_a"
h2h = {}
h2h["mse"] = paired(pd.Series((cands[S_C] - sp) ** 2 - (cands[S_P] - sp) ** 2), day, False)
for key in ("sign60", "sign180", "own60", "own180"):
    h2h[key] = hh(S_C, S_P, key, True)
h2h["blend_vs_prod_mse"] = paired(pd.Series((cands[S_B] - sp) ** 2 - (cands[S_P] - sp) ** 2), day, False)
h2h["blend_vs_cr_mse"] = paired(pd.Series((cands[S_B] - sp) ** 2 - (cands[S_C] - sp) ** 2), day, False)
h2h["blend_vs_prod_sign60"] = hh(S_B, S_P, "sign60", True)
h2h["blend_vs_cr_sign60"] = hh(S_B, S_C, "sign60", True)
h2h["blend_vs_prod_own60"] = hh(S_B, S_P, "own60", True)
h2h["blend_vs_cr_own60"] = hh(S_B, S_C, "own60", True)
h2h["blend_vs_prod_sign180"] = hh(S_B, S_P, "sign180", True)
h2h["blend_vs_cr_sign180"] = hh(S_B, S_C, "sign180", True)
pd.DataFrame(h2h).T.to_csv(OUT / "spread_head_to_head.csv")
add_summary("Spread forecast MSE skill vs 0 (%)", f"{sd[S_P]['skill_pct']:.2f}", f"{sd[S_C]['skill_pct']:.2f}",
            sd[S_C]['skill_pct'] - sd[S_P]['skill_pct'], h2h["mse"], False)
add_summary("Spread corr(pred, realised)", f"{sd[S_P]['corr']:.3f}", f"{sd[S_C]['corr']:.3f}", 100 * (sd[S_C]['corr'] / sd[S_P]['corr'] - 1), h2h["mse"], False)
add_summary("Spread sign hit rate", f"{sd[S_P]['sign_hit']:.3f}", f"{sd[S_C]['sign_hit']:.3f}", 100 * (sd[S_C]['sign_hit'] / sd[S_P]['sign_hit'] - 1),
            paired(pd.Series((np.sign(cands[S_C]) == np.sign(sp)).astype(float) - (np.sign(cands[S_P]) == np.sign(sp)).astype(float)), day, True), True)
add_summary("Frictionless PnL, 60 MW sign (EUR/day)", f"{sd[S_P]['pnl_sign60']:.0f}", f"{sd[S_C]['pnl_sign60']:.0f}", 100 * (sd[S_C]['pnl_sign60'] / sd[S_P]['pnl_sign60'] - 1), h2h["sign60"], True)
add_summary("Frictionless PnL, own sizing, 60 MW cap (EUR/day)", f"{sd[S_P]['pnl_own60']:.0f}", f"{sd[S_C]['pnl_own60']:.0f}", 100 * (sd[S_C]['pnl_own60'] / sd[S_P]['pnl_own60'] - 1), h2h["own60"], True)
add_summary("Frictionless PnL, 180 MW sign (EUR/day)", f"{sd[S_P]['pnl_sign180']:.0f}", f"{sd[S_C]['pnl_sign180']:.0f}", 100 * (sd[S_C]['pnl_sign180'] / sd[S_P]['pnl_sign180'] - 1), h2h["sign180"], True)
pb = h2h["blend_vs_prod_sign60"]; pbc = h2h["blend_vs_cr_sign60"]
add_summary("50/50 blend vs prod S: frictionless 60 MW sign PnL (EUR/day)", f"{sd[S_P]['pnl_sign60']:.0f}", f"{sd[S_B]['pnl_sign60']:.0f}", 100 * (sd[S_B]['pnl_sign60'] / sd[S_P]['pnl_sign60'] - 1), pb, True)

# structural-only production spread (before the final ridge and drift) vs clean room spread_a, and their 50/50 blend
S_ST = "prod_s_struct"
cands["blend50_prod_struct+cr_a"] = 0.5 * (cands[S_ST] + cands[S_C])
for nm in ("blend50_prod_struct+cr_a",):
    s = cands[nm]
    pnl_cache[nm] = dict(sign60=pnl60_sign(s), sign180=pnl60_sign(s, 180), own60=pnl_size(s, K_PROD, 60), own180=pnl_size(s, K_PROD, 180))
    sd[nm] = dict(mse=((s - sp) ** 2).mean(), skill_pct=100 * (1 - ((s - sp) ** 2).mean() / mse0.mean()), corr=corr(s, sp),
                  sign_hit=float((np.sign(s) == np.sign(sp)).mean()), pnl_sign60=pnl_cache[nm]["sign60"].sum() / 331, pnl_own60=pnl_cache[nm]["own60"].sum() / 331,
                  pnl_sign180=pnl_cache[nm]["sign180"].sum() / 331)
h2 = {}
h2["mse"] = paired(pd.Series((cands[S_C] - sp) ** 2 - (cands[S_ST] - sp) ** 2), day, False)
h2["sign60"] = hh(S_C, S_ST, "sign60", True); h2["own60"] = hh(S_C, S_ST, "own60", True); h2["sign180"] = hh(S_C, S_ST, "sign180", True)
bn = "blend50_prod_struct+cr_a"
h2["blend_vs_prod_struct_sign60"] = hh(bn, S_ST, "sign60", True); h2["blend_vs_cr_sign60"] = hh(bn, S_C, "sign60", True)
h2["blend_vs_prod_struct_mse"] = paired(pd.Series((cands[bn] - sp) ** 2 - (cands[S_ST] - sp) ** 2), day, False)
h2["blend_vs_cr_mse"] = paired(pd.Series((cands[bn] - sp) ** 2 - (cands[S_C] - sp) ** 2), day, False)
h2["struct_vs_final_mse"] = paired(pd.Series((cands[S_ST] - sp) ** 2 - (cands[S_P] - sp) ** 2), day, False)
h2["struct_vs_final_sign60"] = hh(S_ST, S_P, "sign60", True)
h2["struct_vs_noshift_sign60"] = hh(S_ST, "prod_S_noshift", "sign60", True)
h2["noshift_vs_final_sign60"] = hh("prod_S_noshift", S_P, "sign60", True)
pd.DataFrame(h2).T.to_csv(OUT / "spread_head_to_head_struct.csv")
add_summary("[struct-only] Prod s_struct vs cr spread_a: MSE skill vs 0 (%)", f"{sd[S_ST]['skill_pct']:.2f}", f"{sd[S_C]['skill_pct']:.2f}", sd[S_C]['skill_pct'] - sd[S_ST]['skill_pct'], h2["mse"], False)
add_summary("[struct-only] Frictionless PnL, 60 MW sign (EUR/day)", f"{sd[S_ST]['pnl_sign60']:.0f}", f"{sd[S_C]['pnl_sign60']:.0f}", 100 * (sd[S_C]['pnl_sign60'] / sd[S_ST]['pnl_sign60'] - 1), h2["sign60"], True)
add_summary("[struct-only] 50/50 blend (prod s_struct + cr_a) vs prod s_struct, 60 MW sign PnL", f"{sd[S_ST]['pnl_sign60']:.0f}", f"{sd[bn]['pnl_sign60']:.0f}", 100 * (sd[bn]['pnl_sign60'] / sd[S_ST]['pnl_sign60'] - 1), h2["blend_vs_prod_struct_sign60"], True)
add_summary("[internal] prod s_struct vs prod final S-hat (after ridge+drift), 60 MW sign PnL", f"{sd[S_P]['pnl_sign60']:.0f}", f"{sd[S_ST]['pnl_sign60']:.0f}", 100 * (sd[S_ST]['pnl_sign60'] / sd[S_P]['pnl_sign60'] - 1), h2["struct_vs_final_sign60"], True)

# ---------------- 5. self-impact
Ks = {"0.0195 (prod)": 0.0195, "0.066 (cr low)": 0.066, "0.085 (cr central)": 0.085}
sizing = []
for src, s in (("prod_S_final", cands[S_P]), ("cr_spread_a", cands[S_C]), ("blend50", cands[S_B])):
    for cap in (60, 180):
        for ks_n, ks in Ks.items():
            q = np.minimum(cap, np.abs(s) / (2 * ks))
            for kt_n, kt in Ks.items():
                pnl = q * (np.sign(s) * sp - kt * q)
                sizing.append(dict(S=src, cap=cap, K_size=ks_n, K_true=kt_n, net_eur_day=pnl.sum() / 331, mean_q=q.mean(), share_at_cap=float((q >= cap - 1e-9).mean()),
                                   t=nw_t(pd.Series(pnl).groupby(day.values).sum().values)))
sz = pd.DataFrame(sizing); sz.to_csv(OUT / "self_impact_sizing.csv", index=False)
# paired: size at 0.0195 vs K_true-matched sizing for prod S
sz_p = []
S = cands[S_P]
for cap in (60, 180):
    for kt_n, kt in Ks.items():
        if kt == 0.0195: continue
        q0 = np.minimum(cap, np.abs(S) / (2 * 0.0195)); q1 = np.minimum(cap, np.abs(S) / (2 * kt))
        d = q1 * (np.sign(S) * sp - kt * q1) - q0 * (np.sign(S) * sp - kt * q0)
        pr = paired(pd.Series(d), day, True, "sum")
        sz_p.append(dict(cap=cap, K_true=kt_n, gain_of_matched_size_eur_day=pr["mean_diff"], t=pr["t"], months=f"{pr['months_cr_better']}/{pr['months_cr_worse']}"))
pd.DataFrame(sz_p).to_csv(OUT / "self_impact_paired.csv", index=False)
qstar = {}
absS = np.abs(S)
for kn, k in {"prod 0.0195": 0.0195, "cr DA-only 0.00616": 0.00616, "0.066": 0.066, "0.085": 0.085}.items():
    for cap in (60, 180):
        q = np.minimum(cap, absS / (2 * k))
        qstar[f"{kn} cap{cap}"] = dict(mean_q=q.mean(), median_q=np.median(q), share_cap=float((q >= cap - 1e-9).mean()), q_at_median_absS=min(cap, np.median(absS) / (2 * k)))

# ---------------- 6. context: team + book faithfulness
Pb = P.copy()
Pb["team_mwh"] = df.team_mwh.values; Pb["team_pnl"] = df.team_pnl.values; Pb["spread"] = sp; Pb["day"] = day.values
traded = Pb[(Pb.team_mwh.abs() > 1e-9) & (Pb.net_mw.abs() > 1e-9)]
agree_all = (np.sign(traded.team_mwh) == np.sign(traded.net_mw)).mean()
monthly = traded.assign(m=traded.day.str[:7], a=(np.sign(traded.team_mwh) == np.sign(traded.net_mw))).groupby("m").a.agg(["mean", "size"])
dailyag = traded.assign(a=(np.sign(traded.team_mwh) == np.sign(traded.net_mw))).groupby("day").a.mean()
monthly["team_trade_share"] = Pb.assign(m=Pb.day.str[:7], tr=Pb.team_mwh.abs() > 1e-9).groupby("m").tr.mean()
monthly.to_csv(OUT / "book_vs_receipts_monthly.csv")
# whole R2 (393 d) and test window
allR = Pb  # P is test-window only; compute for full R2 from prod frames
pf = prods["p1"].merge(team, on="delivery_utc", how="left")
tr_all = pf[(pf.team_mwh.abs() > 1e-9) & (pf.net_mw.abs() > 1e-9)]
agree_393 = (np.sign(tr_all.team_mwh) == np.sign(tr_all.net_mw)).mean()
dday = tr_all.assign(a=(np.sign(tr_all.team_mwh) == np.sign(tr_all.net_mw))).groupby("day").a.mean()
worst_days = dday[dday < 0.5].index.tolist()
agree_by_win = {}
for nm, (a, b) in {"2025-07-31..2025-09-30": ("2025-07-31", "2025-09-30"), "test 2025-10-01..2026-08-27": (START, STOP)}.items():
    x = tr_all[(tr_all.day >= a) & (tr_all.day <= b)]
    agree_by_win[nm] = float((np.sign(x.team_mwh) == np.sign(x.net_mw)).mean())
# v2rs book frictionless pnl vs team receipts
book_pnl = (Pb.net_mw * Pb.spread)
team_pnl_day = pd.Series(Pb.team_pnl.values).groupby(day.values).sum()
book_pnl_day = book_pnl.groupby(day.values).sum()
tp = paired(pd.Series(book_pnl.values - Pb.team_pnl.values), day, True, "sum")
ctx = dict(team_pnl_per_day=float(team_pnl_day.mean()), team_t=nw_t(team_pnl_day.values), book_frictionless_per_day=float(book_pnl_day.mean()),
           book_vs_team=tp, agree_test=float(agree_all), agree_393=float(agree_393), agree_by_window=agree_by_win,
           team_trade_hours_share=float((Pb.team_mwh.abs() > 1e-9).mean()), n_both=int(len(traded)), days_agree_lt50=worst_days,
           n_days_agree_lt50=len(worst_days), team_src_counts=df.drop_duplicates("day").team_src.value_counts().to_dict(),
           first_day_fallback=prods["p1"].loc[~prods["p1"].book_hit, "day"].unique().tolist())
# spread-of-book vs cr: also agreement of cr sign with team
ctx["cr_spread_a_sign_agree_with_team"] = float((np.sign(df.spread_a[traded.index]) == np.sign(traded.team_mwh)).mean()) if False else None

# ---------------- save
summ = pd.DataFrame(res_rows)
summ.to_csv(OUT / "summary_table.csv", index=False)
pd.DataFrame(detail).T.to_csv(OUT / "detail_metrics.csv", header=False)
json.dump(dict(ctx=ctx, qstar=qstar, thermal=th, da=dd, spread=sd, h2h=h2h), open(OUT / "extra.json", "w"), indent=1, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o))
# per-hour join for reuse
keep = df[["delivery_utc", "day", "spread", "da", "spread_a", "spread_b", "team_mwh", "team_pnl"]].copy()
keep["prod_S_final"] = cands[S_P]; keep["prod_S_noshift"] = cands["prod_S_noshift"]; keep["prod_s_struct"] = cands["prod_s_struct"]; keep["prod_net_mw"] = P.net_mw.values
keep["prod_dhat"] = pr_d; keep["cr_da_pred"] = da_cr_pred
for tech, aux in level_cache.items():
    keep[f"{tech}_real"] = aux["real"]; keep[f"{tech}_prod_level"] = aux["pr_level"]; keep[f"{tech}_cr_level"] = aux["cr_level"]
keep.to_parquet(OUT / "joined_hourly.parquet")
pd.set_option("display.width", 250, "display.max_colwidth", 80)
print(summ.to_string()); print(pd.DataFrame(detail).T.to_string()); print(json.dumps(ctx, indent=1, default=str)); print(pd.DataFrame(sd).T.to_string())
print(pd.DataFrame(h2h).T.to_string()); print(sz.to_string()); print(pd.DataFrame(sz_p).to_string()); print(pd.DataFrame(qstar).T.to_string()); print(monthly)
