"""Adversarial verification of WREV_wf_all (README / out_eval.txt). Read-only, no API, no bot/ edits.

  nice .venv/bin/python -I research/dayside3_wind/verify_WREV_wf_all.py > research/dayside3_wind/out_verify_WREV.txt
Recomputes the re-clear (β = 0.10, cap 180) and the proxy for WREV wf_all independently of eval_res.pkl, then probes:
γ path, 2023Q4 warm-up fit, sign/shrink behaviour, constant-γ and lagged-feature variants, era/fresh splits, tiers.
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval as ev  # noqa: E402
import wf  # noqa: E402

D = ev.D
FRESH = ev.FRESH
CAP = 180.0


def daily(s):
    return s.groupby(lambda t: t.floor("D")).sum()


def report(tag, dd):
    er = ev.era_of(dd.index)
    out = {}
    for e in ("hist", "live20", "live60"):
        s = dd[er == e]
        if len(s) > 4:
            st = ev.stats(s)
            out[e] = st
            print(f"  {tag} {e:9s} {ev.fmt(st)}")
    for nm, m in (("pre-fresh", (dd.index < FRESH) & (er == "live60")), ("fresh", dd.index >= FRESH)):
        s = dd[m]
        if len(s) > 4:
            st = ev.stats(s)
            out[nm] = st
            print(f"  {tag} {nm:9s} {ev.fmt(st)}")
    return out


def main():
    X = wf.frame()
    g = wf.walk(X, "wrev", "2023-07-01", 120)
    gh = X.day.map(g).to_numpy()
    add_wf = pd.Series(np.nan_to_num(gh * X.wrev.to_numpy()), index=X.index)
    C = pd.read_parquet(D / "cand.parquet")
    print("max |my add - cand add| =", float(np.nanmax(np.abs(add_wf - (C.s_WREV_wf_all - C.shat)))))

    # walk-forward fits: show each refit γ and training-end date (≤ D-2)
    gq = g.dropna()
    print("first fits:", gq[gq.diff().fillna(1) != 0].head(6).round(2).to_dict())

    # shrink check: does the tilt systematically oppose Ŝ?
    ok = X.dropna(subset=["shat", "spread"])
    a = add_wf.reindex(ok.index)
    opp = (np.sign(a) == -np.sign(ok.shat)) & (a != 0)
    print(f"tilt opposes Ŝ in {opp.mean():.3f} of hours, aligns in {((np.sign(a) == np.sign(ok.shat)) & (a != 0)).mean():.3f}; "
          f"median |add|/|Ŝ| {np.nanmedian(np.abs(a) / np.abs(ok.shat).clip(lower=1e-3)):.3f}; "
          f"corr(add, Ŝ) {np.corrcoef(a, ok.shat)[0, 1]:+.3f}")
    era = ev.era_of(ok.index)
    for e in ("hist", "live20", "live60"):
        m = era == e
        print(f"  {e}: corr(wrev, Ŝ) {np.corrcoef(ok.wrev[m].fillna(0), ok.shat[m])[0,1]:+.3f}, "
              f"corr(wrev, spread | raw) {np.corrcoef(ok.wrev[m].fillna(0), ok.spread[m])[0,1]:+.3f}, "
              f"sd(add) {a[m].std():.2f} vs sd(Ŝ) {ok.shat[m].std():.2f}")

    # in-era OLS slope of spread on wrev given Ŝ (descriptive; uses era data)
    for e in ("hist", "live20", "live60"):
        m = (era == e) & ok.wrev.notna().to_numpy()
        A = np.column_stack([np.ones(m.sum()), ok.shat[m], ok.wrev[m]])
        b, *_ = np.linalg.lstsq(A, ok.spread[m].to_numpy(), rcond=None)
        print(f"  {e}: in-era γ (spread ~ 1 + Ŝ + wrev) = {b[2]:+.2f}, Ŝ slope {b[1]:+.2f}")

    # re-clear recompute
    recs = pickle.load(open(ev.ROOT / "research/deep_audit/r3_OOS/out/hours_base.pkl", "rb"))
    last = max(r["t"] for r in recs).floor("D")
    recs = recs + ev.late_records(last)
    T = pd.DatetimeIndex([r["t"] for r in recs])
    base_s = np.array([r["s"] for r in recs])
    print(f"re-clear hours {len(recs)} days {T.floor('D').nunique()} {T.min().date()}..{T.max().date()}")
    pb = daily(pd.Series(ev.reclear(recs, base_s, CAP), index=T))
    print(f"base rc β=0.10 cap 180: live60 {pb[pb.index < FRESH].mean():+.0f} €/d, fresh {pb[pb.index >= FRESH].mean():+.0f}")

    variants = {"WREV_wf_all": add_wf}
    # fix probes (all gate-legal): skip the γ>0 warm-up (2023Q4) -> min 180 days; constant γ = -1 (no fit)
    g180 = wf.walk(X, "wrev", "2023-07-01", 180)
    variants["wf_all_min180"] = pd.Series(np.nan_to_num(X.day.map(g180).to_numpy() * X.wrev.to_numpy()), index=X.index)
    variants["const_-1"] = pd.Series(np.nan_to_num(-1.0 * X.wrev.to_numpy()), index=X.index)
    # placebo: wrev of the same hour 7 days earlier (should be null if the effect is real hourly info)
    wl = X.wrev.shift(24 * 7 - 0, freq="h").reindex(X.index)
    variants["placebo_lag7d"] = pd.Series(np.nan_to_num(gh * wl.to_numpy()), index=X.index)

    res = {}
    for nm, add in variants.items():
        print(f"\n== {nm}")
        sx = ok.shat + add.reindex(ok.index).fillna(0)
        bpx = daily(pd.Series(ev.proxy(ok.shat.to_numpy(), ok.spread.to_numpy(), CAP), index=ok.index))
        cpx = daily(pd.Series(ev.proxy(sx.to_numpy(), ok.spread.to_numpy(), CAP), index=ok.index))
        res[(nm, "px")] = report("px", cpx - bpx)
        ar = add.reindex(T).fillna(0).to_numpy()
        crc = daily(pd.Series(ev.reclear(recs, base_s + ar, CAP), index=T))
        res[(nm, "rc")] = report("rc", crc - pb)
        if nm == "WREV_wf_all":
            dd = (cpx - bpx)
            h = dd[ev.era_of(dd.index) == "hist"]
            for lab, m in (("2023H2", h.index < pd.Timestamp("2024-01-01", tz="UTC")),
                           ("2024", h.index >= pd.Timestamp("2024-01-01", tz="UTC"))):
                print(f"  px hist {lab}: {ev.fmt(ev.stats(h[m]))}")
            r = crc - pb
            print("  rc top-5 days:", r.nlargest(5).round(0).to_dict())
            print("  rc bottom-5 days:", r.nsmallest(5).round(0).to_dict())
    # tiers for the headline
    th = res[("WREV_wf_all", "px")]["hist"]["t"]
    tl = res[("WREV_wf_all", "rc")]["live60"]["t"] if "live60" in res[("WREV_wf_all", "rc")] else np.nan
    print(f"\nTier B z = (t_hist + t_live)/sqrt2 = ({th:+.2f} + {tl:+.2f})/1.414 = {(th + tl) / np.sqrt(2):+.2f}; "
          f"same sign: {np.sign(th) == np.sign(tl)}")


if __name__ == "__main__":
    main()
