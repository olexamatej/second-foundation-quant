"""sf_r8_dd step A: day-level dataset (history + live), walk-forward ridge for r_D = mean(spread - Ŝ) over D.
Writes out/days.parquet (features, target, r̂ walk-forward / frozen) and out/a.txt.
Run: nice .venv/bin/python -I research/sf_r8_dd/a.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from bot import backtest as bk  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
FEAT = ["m010", "r7", "da1", "dda", "shm", "dgap", "wkend"]
LAM = 10.0


def hourly_history() -> pd.DataFrame:
    p = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY))[["delivery_utc", "da", "spread"]]
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc")
    rec = rec.assign(dh=rec.d_hat + rec["shift"])[["delivery_utc", "s_hat", "dh"]]
    return p.merge(rec, on="delivery_utc", how="left")


def lastval(path, key):
    d = {}
    for line in open(path):
        r = json.loads(line)
        d[pd.Timestamp(r["delivery_utc"])] = r[key]
    return pd.Series(d)


def hourly_live() -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        for h in x["hours"]:
            da, re = h.get("day_ahead_price_eur_mwh"), h.get("realised_price_eur_mwh")
            rows.append(dict(delivery_utc=pd.Timestamp(h["delivery_utc"]), da=da,
                             spread=(re - da) if (re is not None and da is not None) else np.nan, cap=x.get("cap_mw")))
    p = pd.DataFrame(rows)
    sh = lastval(ROOT / "runs/live/v2rb_shat.jsonl", "s_hat").rename("s_hat")
    sf = pd.read_parquet(ROOT / "data/shat_full.parquet")  # logged_v2r == v2rb_shat log (corr 1.000); fills 2025-05..10
    sf = sf.dropna(subset=["logged_v2r"]).set_index(pd.to_datetime(sf.dropna(subset=["logged_v2r"]).delivery_utc, utc=True))
    sh = sh.combine_first(sf.logged_v2r).rename("s_hat")
    dh = lastval(ROOT / "runs/live/v2rd_dhat.jsonl", "d_hat").rename("dh")
    p = p.merge(sh, left_on="delivery_utc", right_index=True, how="left")
    return p.merge(dh, left_on="delivery_utc", right_index=True, how="left")


def day_table(h: pd.DataFrame) -> pd.DataFrame:
    h = h.copy()
    h["day"] = h.delivery_utc.dt.tz_convert("UTC").dt.normalize()
    h["hr"] = h.delivery_utc.dt.hour
    g = h.groupby("day")
    d = pd.DataFrame({
        "y": g.spread.mean(),                     # day mean spread
        "nsp": g.spread.count(),
        "da": g.da.mean(),
        "m010_own": h[h.hr <= 10].groupby("day").spread.mean(),
        "shm": g.s_hat.mean(),
        "nsh": g.s_hat.count(),
        "dhm": g.dh.mean(),
    })
    if "cap" in h:
        d["cap"] = g.cap.first()
    d = d.asfreq("D")
    d["r"] = d.y - d.shm                          # target: day residual the model misses
    d["m010"] = d.m010_own.shift(1)               # D-1 hours 00..10, settled before the D-1 12:00 gate
    d["r7"] = d.y.shift(2).rolling(6, min_periods=3).mean()  # D-7..D-2
    d["da1"] = d.da.shift(1) - d.da.shift(2).rolling(28, min_periods=10).mean()
    d["dda"] = d.da.shift(1) - d.da.shift(2)
    d["dgap"] = d.dhm - d.da.shift(1)
    d["wkend"] = (d.index.day_of_week >= 5).astype(float)
    return d


def ridge_fit(X, y):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    A = Z.T @ Z + LAM * np.eye(Z.shape[1])
    b = np.linalg.solve(A, Z.T @ (y - y.mean()))
    return mu, sd, b, y.mean()


def ridge_pred(m, X):
    mu, sd, b, c = m
    return c + ((X - mu) / sd) @ b


def ok(d):
    return d[FEAT + ["r"]].notna().all(axis=1) & (d.nsh >= 18) & (d.nsp >= 20)


def walk_forward(d: pd.DataFrame, start_idx: int = 120, step: int = 30) -> pd.Series:
    good = d[ok(d)]
    out = pd.Series(np.nan, index=d.index)
    days = good.index
    for i in range(start_idx, len(days), step):
        tr = good.loc[: days[i - 1]]
        te = good.loc[days[i]: days[min(i + step, len(days)) - 1]]
        m = ridge_fit(tr[FEAT].to_numpy(float), tr.r.to_numpy(float))
        out.loc[te.index] = ridge_pred(m, te[FEAT].to_numpy(float))
    return out


def tstat_corr(a, b):
    m = a.notna() & b.notna()
    c = np.corrcoef(a[m], b[m])[0, 1]
    n = int(m.sum())
    return c, c * np.sqrt((n - 2) / max(1e-9, 1 - c * c)), n


def report(name, d, col, lines):
    m = d[col].notna() & d.r.notna()
    x = d[m]
    c, t, n = tstat_corr(x[col], x.r)
    cy, ty, _ = tstat_corr(x[col], x.y)
    hit = float((np.sign(x[col]) == np.sign(x.r)).mean())
    hity = float((np.sign(x[col] + x.shm) == np.sign(x.y)).mean())
    hit_sh = float((np.sign(x.shm) == np.sign(x.y)).mean())
    lines.append(f"{name:28s} n={n:4d} corr(r̂,r)={c:+.3f} (t {t:+.2f})  corr(r̂,y)={cy:+.3f} (t {ty:+.2f})  "
                 f"hit sign r={hit:.3f}  hit sign y: Ŝm+r̂={hity:.3f} vs Ŝm={hit_sh:.3f}")


def main():
    lines = []
    H = day_table(hourly_history())
    H = H.loc["2023-07-01":"2024-12-31"]
    H["rhat"] = walk_forward(H)
    Hok = H[ok(H)]
    mfull = ridge_fit(Hok[FEAT].to_numpy(float), Hok.r.to_numpy(float))
    lines.append("history full-sample ridge coefs (z units, €/MWh per sd): " +
                 ", ".join(f"{f} {b:+.2f}" for f, b in zip(FEAT, mfull[2])) + f", const {mfull[3]:+.2f}")
    lines.append(f"history sd(r) {Hok.r.std():.2f}, sd(y) {Hok.y.std():.2f}, sd(shm) {Hok.shm.std():.2f}")
    # univariate OOS-free diagnostics (history, full sample)
    for f in FEAT:
        c, t, n = tstat_corr(Hok[f], Hok.r)
        lines.append(f"  hist corr({f}, r) {c:+.3f} (t {t:+.2f}) n {n}")
    report("history walk-forward OOS", H, "rhat", lines)

    L = day_table(hourly_live())
    L = L.loc["2025-01-15":]
    L["dgap_missing"] = L.dgap.isna() & (L.nsh >= 18)
    L["dgap"] = L.dgap.fillna(Hok.dgap.mean())  # deviation: live D̂ log missing 2025-05..11 -> neutral fill
    Lg = ok(L)
    L["rhat_frozen"] = np.where(Lg, ridge_pred(mfull, L[FEAT].fillna(0).to_numpy(float)), np.nan)
    # expanding history+live (secondary)
    both = pd.concat([H.assign(src="h"), L.assign(src="l")])
    both["rhat_exp"] = walk_forward(both, start_idx=len(Hok))
    L["rhat_exp"] = both.loc[both.src == "l", "rhat_exp"].to_numpy()
    lines.append(f"live sd(r) {L[Lg].r.std():.2f}, sd(y) {L[Lg].y.std():.2f}; feature means hist vs live: " +
                 ", ".join(f"{f} {Hok[f].mean():+.1f}/{L[Lg][f].mean():+.1f}" for f in FEAT))
    for f in FEAT:
        c, t, n = tstat_corr(L[Lg][f], L[Lg].r)
        cy, ty, _ = tstat_corr(L[Lg][f], L[Lg].y)
        chy, thy, _ = tstat_corr(Hok[f], Hok.y)
        lines.append(f"  live corr({f}, r) {c:+.3f} (t {t:+.2f}) n {n} | day dir y: live {cy:+.3f} (t {ty:+.2f}), hist {chy:+.3f} (t {thy:+.2f})")
    L60 = L[L.cap == 60]
    report("live ALL frozen", L, "rhat_frozen", lines)
    report("live 60MW frozen (PRIMARY)", L60, "rhat_frozen", lines)
    report("live 60MW expanding", L60, "rhat_exp", lines)
    report("live 20MW frozen", L[L.cap == 20], "rhat_frozen", lines)
    for a, b in [("2025-07-31", "2025-11-02"), ("2025-12-01", "2026-03-31"), ("2026-04-01", "2026-07-31")]:
        report(f"live 60MW {a[:7]}..{b[:7]}", L60.loc[a:b], "rhat_frozen", lines)
    # one-sided days: regime from teams_all
    try:
        T = json.load(open("/tmp/k180/teams_all.json"))
        reg = pd.Series({pd.Timestamp(r["day"], tz="UTC"): r["regime"] for r in T["daily"]})
        L["regime"] = reg.reindex(L.index).to_numpy()
        lines.append(f"live days with D̂ missing (dgap neutral-filled): {int(L.dgap_missing.sum())}")
        lines.append("regimes: " + str(L.regime.value_counts().to_dict()))
        os_ = L[(L.cap == 60) & L.regime.notna() & (L.regime != "mixed")]
        report("live 60MW one-sided frozen", os_, "rhat_frozen", lines)
    except FileNotFoundError:
        pass
    H.assign(src="h").to_parquet(OUT / "days_hist.parquet")
    L.assign(src="l").to_parquet(OUT / "days_live.parquet")
    (OUT / "a.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
