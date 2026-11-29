"""Live re-clear: H13 (baseline) vs H13 with all volumes ×s on days U(D) > walk-forward q80, on sf_r5_nh base curves.
Plus calibration of U vs |spread − Ŝ| (live). Run: .venv/bin/python -I research/sf_r6_un/live.py > research/sf_r6_un/out_live.txt"""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
OUT = Path(__file__).resolve().parent / "out"
NH = ROOT / "research/sf_r5_nh/out"
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.02, 0.028)


def wf_flag(u: pd.Series, q=0.8, minn=60):
    u = u.sort_index(); f = pd.Series(False, index=u.index); thr = pd.Series(np.nan, index=u.index)
    for i, d in enumerate(u.index):
        prev = u.iloc[:i].dropna()
        if len(prev) >= minn:
            thr[d] = prev.quantile(q); f[d] = u[d] > thr[d]
    return f, thr


def tstat(x):
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def main():
    U = pd.read_parquet(OUT / "u_live.parquet")
    flags = {}
    for c in ("U1", "U2", "NT"):
        flags[c], _ = wf_flag(U[c])
    recs = pickle.load(open(NH / "hours_base.pkl", "rb"))
    rs.WEAK_S = 13.0
    rows = []
    for r in recs:
        dd = pd.Timestamp(r["day"], tz="UTC")
        if dd not in U.index:
            continue
        bk = rs.ladder(float(r["s"]), r["d"], 60.0, 10, LO, HI)
        if not bk:
            continue
        rec = dict(day=dd, hour=r["hour"])
        for sc in (1.0, 0.5, 0.33):
            b2 = [(sd, p, v * sc) for sd, p, v in bk]
            _, pb, fb = clear_book(r["p"], r["S"], r["D"], b2)
            n = float(sum(f if o[0] == "buy" else -f for o, f in zip(b2, fb)))
            for k in KS:
                rec[f"{sc}|{k}"] = n * (r["real"] - k * (n - r["net_act"]) - pb)
        rows.append(rec)
    R = pd.DataFrame(rows)
    D = R.groupby("day").sum(numeric_only=True).drop(columns="hour")
    print(f"re-clear coverage {len(R)} hours, {len(D)} days {D.index.min().date()}..{D.index.max().date()}")
    for k in KS:
        print(f"baseline H13 K{k}: {D[f'1.0|{k}'].mean():+.0f}/d")
    halves = {"full": (D.index >= "2025-07-31"), "H1 07-31..11-30": D.index < "2025-12-01", "H2 12-01..04-25": D.index >= "2025-12-01"}
    res = []
    for uc in ("U1", "U2", "NT"):
        fl = flags[uc].reindex(D.index).fillna(False)
        print(f"\n== {uc}: flagged {fl.sum()} / {len(D)} days ({fl.mean():.2f}); worst days flagged: " +
              ", ".join(f"{d}:{bool(flags[uc].get(pd.Timestamp(d, tz='UTC'), np.nan))}" for d in ("2026-02-09", "2026-01-22", "2025-09-14", "2025-08-24")))
        for sc in (0.5, 0.33):
            for k in KS:
                dl = (D[f"{sc}|{k}"] - D[f"1.0|{k}"]).where(fl, 0.0)
                for hn, m in halves.items():
                    x = dl[m]
                    ex5 = x.drop(x.nlargest(5).index).sum()
                    mo = x.groupby(x.index.strftime("%Y-%m")).sum()
                    res.append(dict(U=uc, s=sc, K=k, win=hn, n=len(x), mean=x.mean(), t=tstat(x), tot=x.sum(), ex5=ex5,
                                    mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()), months=" ".join(f"{i[2:]}:{v/1e3:+.0f}" for i, v in mo.items())))
    res = pd.DataFrame(res)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 200)
    print(res.drop(columns="months").round(2).to_string(index=False))
    print("\nmonths (K0.02, k€):")
    for _, r in res[(res.K == 0.02) & (res.win == "full")].iterrows():
        print(f"  {r.U} s{r.s}: {r.months}")
    res.to_csv(OUT / "live_res.csv", index=False)
    # flagged-day baseline PnL: is the baseline worse on high-U days?
    for uc in ("U1", "U2", "NT"):
        fl = flags[uc].reindex(D.index).fillna(False)
        b = D["1.0|0.02"]
        print(f"{uc}: H13 PnL flagged {b[fl].mean():+.0f}/d (n {fl.sum()}, sd {b[fl].std():.0f}) vs rest {b[~fl].mean():+.0f}/d (sd {b[~fl].std():.0f})")
    # calibration: |spread - Ŝ| vs U (live, hours 06-23, all live days with Ŝ)
    sh = pd.read_parquet(NH / "shat_full.parquet").set_index("delivery_utc")
    sh = sh[(sh.index.hour >= 6) & sh.spread.notna() & sh.s_final.notna()]
    sh["err"] = (sh.spread - sh.s_final).abs(); sh["aspr"] = sh.spread.abs()
    de = sh.groupby(sh.index.floor("D"))[["err", "aspr"]].mean()
    uh = pd.read_parquet(OUT / "uh_live.parquet")
    print("\nCALIBRATION live (day-level, hours 06-23):")
    for uc in ("U1", "U2", "NT"):
        j = de.join(U[uc], how="inner").dropna(); fl = flags[uc].reindex(j.index).fillna(False)
        for per, m in [("all", j.index >= "2025-01-01"), ("60MW 07-31..", j.index >= "2025-07-31")]:
            jj = j[m]; rho, p = spearmanr(jj[uc], jj.err); n = len(jj)
            t = rho * np.sqrt((n - 2) / (1 - rho ** 2))
            ratio = jj.err[fl[m]].mean() / jj.err[~fl[m]].mean()
            rho2, _ = spearmanr(jj[uc], jj.aspr)
            print(f"  {uc} {per:13s} n {n}: Spearman(U, mean|spread−Ŝ|) {rho:+.3f} (t {t:+.2f}); err ratio flagged/rest {ratio:.2f}; Spearman(U, mean|spread|) {rho2:+.3f}")
    # hour level for U1/U2
    hj = sh.join(uh[["u1h", "u2h"]], how="inner")
    for c in ("u1h", "u2h"):
        rho, _ = spearmanr(hj[c], hj.err); print(f"  hour-level {c}: Spearman {rho:+.3f} (n {len(hj)})")


if __name__ == "__main__":
    main()
