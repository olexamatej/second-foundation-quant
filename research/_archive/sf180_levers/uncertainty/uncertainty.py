"""Pre-registered recent-own-error score U and rule "cap × 0.5 if U_D > q" (see README.md).

  .venv/bin/python -I research/sf180_levers/uncertainty/uncertainty.py hist [--procs 8]
  SF_SNAP=/tmp/sfx/rollback .venv/bin/python -I research/sf180_levers/uncertainty/uncertainty.py live
History: research/sizing engine (rollback A sizer), A and H = A with cap 90 at 180 MW/10, K 0.0087/0.02/0.028.
Live: research/shadow_eval re-clear with candidates A and H (scale 0.5). The rule's day = H if flagged else A.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "out"
WIN = (2, 7)  # D−7..D−2
MIN_DAYS = 4
MULT = 0.5
Q_PCT = 80


def score(err: pd.DataFrame) -> pd.Series:
    """err: day, s_hat_sign, s (realised − DA). U_D over days D−7..D−2 (|s|-weighted wrong-side share)."""
    e = err[(err.sgn != 0) & np.isfinite(err.s)].copy()
    e["w"] = e.s.abs()
    e["bad"] = e.w * (np.sign(e.s) != e.sgn)
    g = e.groupby("day")[["w", "bad"]].sum()
    g.index = pd.to_datetime(g.index)
    out = {}
    for D in pd.date_range(g.index.min(), g.index.max() + pd.Timedelta(days=WIN[0]), freq="D"):
        w = g[(g.index >= D - pd.Timedelta(days=WIN[1])) & (g.index <= D - pd.Timedelta(days=WIN[0]))]
        if len(w) >= MIN_DAYS and w.w.sum() > 0:
            out[D.strftime("%Y-%m-%d")] = w.bad.sum() / w.w.sum()
    return pd.Series(out, name="U")


def stats(x: pd.Series) -> dict:
    x = x.dropna()
    mo = x.groupby(pd.Index(x.index.astype(str).str[:7])).sum()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if x.std() > 0 else np.nan
    return dict(days=len(x), delta_eur_d=x.mean(), t=t, drop_top5=x.sort_values().iloc[:-5].mean(),
                months_pos=int((mo > 0).sum()), months_neg=int((mo < 0).sum()))


def hist(procs: int) -> None:
    sys.path[:0] = [str(ROOT), str(ROOT / "research/sizing"), str(ROOT / "research/own_impact")]
    import evaluate as ev
    import sizing180  # noqa: F401  (registers v2rs<k>_<off>_<frac> and cap<C>)
    from bot import backtest as bk

    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc")
    px = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY)).set_index("delivery_utc")
    rec = rec.join(px[["da", "realised"]], on="delivery_utc")
    err = pd.DataFrame({"day": rec.day.astype(str), "sgn": np.sign(rec.s_hat), "s": rec.realised - rec.da})
    U = score(err)
    days = sorted(rec.day.astype(str).unique())
    U = U.reindex(days)
    q = float(np.nanpercentile(U[[d < "2024-01-01" for d in U.index]], Q_PCT))
    flag = (U > q).fillna(False)
    print(f"q (P{Q_PCT} of U on 2023 H2) = {q:.4f}; flagged days: 2023 {int(flag[flag.index < '2024'].sum())}, "
          f"2024 {int(flag[flag.index >= '2024'].sum())} of {len(flag)}")
    pd.DataFrame({"U": U, "flag": flag}).to_csv(OUT / "hist_score.csv", index_label="day")
    rows = []
    for k in (0.0087, 0.02, 0.028):
        out = OUT / "hist" / f"kr{k:g}"
        if not (out / "cap90_180_10.csv").exists():
            sys.argv = ["evaluate.py", "--limits", "180", "--variants", "v2rs0.0195_20_0.5", "cap90", "--kreal", str(k),
                        "--procs", str(procs), "--out", str(out)]
            ev.main()
        A = pd.read_csv(out / "v2rs0.0195_20_0.5_180_10.csv").set_index("day").pnl
        H = pd.read_csv(out / "cap90_180_10.csv").set_index("day").pnl
        d = (H - A).where(flag.reindex(A.index).fillna(False), 0.0)
        for name, sel in (("all", d), ("2023H2", d[d.index < "2024"]), ("2024", d[d.index >= "2024"])):
            rows.append(dict(K=k, window=name, A_eur_d=A.reindex(sel.index).mean(), **stats(sel)))
        fd = (H - A)[flag.reindex(A.index).fillna(False)]
        rows.append(dict(K=k, window="flagged-only", A_eur_d=A.reindex(fd.index).mean(), **stats(fd)))
    S = pd.DataFrame(rows)
    S.to_csv(OUT / "hist_summary.csv", index=False)
    print(S.round(2).to_string(index=False))
    # diagnostic: does U predict A's PnL at all? (Spearman of U vs next-day A PnL, K 0.02)
    A = pd.read_csv(OUT / "hist/kr0.02/v2rs0.0195_20_0.5_180_10.csv").set_index("day").pnl
    j = pd.concat([U, A], axis=1).dropna()
    print(f"diag: spearman(U_D, A pnl_D) = {j.corr(method='spearman').iloc[0, 1]:.3f} (n {len(j)})")


def live() -> None:
    sys.path[:0] = [str(ROOT), str(ROOT / "research/shadow_eval"), str(ROOT / "research/sf60_diag/rollback")]
    import evaluate as sev
    import live as rb  # noqa: F401  (installs the hour tap and the scale/night book hook)

    sev.CANDS = {"A": dict(k_real=0.0195, off=20.0), "H": dict(k_real=0.0195, off=20.0, scale=MULT)}
    sev.OUT = OUT / "live"
    sev.OUT.mkdir(parents=True, exist_ok=True)
    days = sev.live_days()
    err = [{"day": d, "sgn": 1.0 if h["side"] == "buy" else -1.0, "s": h["realised"] - h["da"]}
           for d, r in days.items() for h in r["hours"] if h.get("realised") is not None and h.get("da") is not None]
    U = score(pd.DataFrame(err))
    hq = pd.read_csv(OUT / "hist_score.csv").set_index("day").U
    q = float(np.nanpercentile(hq[hq.index < "2024-01-01"], Q_PCT))
    sev.main()
    Hh = pd.read_csv(sev.OUT / "daily_hours.csv")
    flag = U.reindex(sorted(Hh.day.unique())) > q
    print(f"\nq = {q:.4f}; live days flagged {int(flag.sum())} of {len(flag)}: {list(flag[flag].index)}")
    rows = []
    for st, sub in (("p180", Hh), ("p60", Hh), ("actual60", Hh[Hh.cap == 60])):
        st_col = "actual" if st.startswith("actual") else st
        for k in sev.K_REALISED:
            A = sub.groupby("day")[f"pnl_{st_col}_A_{k}"].sum()
            H = sub.groupby("day")[f"pnl_{st_col}_H_{k}"].sum()
            d = (H - A).where(flag.reindex(A.index).fillna(False), 0.0)
            rows.append(dict(setting=st, K=k, A_eur_d=A.mean(), flagged=int(flag.reindex(A.index).fillna(False).sum()),
                             **stats(d)))
    S = pd.DataFrame(rows)
    S.to_csv(OUT / "live_summary.csv", index=False)
    print(S.round(2).to_string(index=False))
    pd.DataFrame({"U": U}).to_csv(OUT / "live_score.csv", index_label="day")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["hist", "live"])
    ap.add_argument("--procs", type=int, default=8)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    hist(a.procs) if a.mode == "hist" else live()
