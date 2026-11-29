"""Gate-legal leader-mimic increments over our logged live book, and single-factor increments from the EQF decode.
Increment Delta on top of our logged net q_us (book B = clip(q_us + Delta, +-cap)):
  dPnL_h = Delta*y - K*Delta*q_us - K*Delta^2    (from pnl = q*(y + K q_us) - K q^2, own logged impact removed)
  generalised: dPnL_h = Delta*(y + K*q_log) - K*((B0+Delta)^2 - B0^2), B0 = base book, q_log = our logged net.
hist = pre-r3 2025-07-31..2026-11-22 (r2 VM CSVs), B0 = live-book proxy from research/live180_incr (S-hat + shape14x2 +
jump 80/40), Delta rescaled to cap 180; live = r3 2026-11-23..last complete krejzac day, B0 = our logged net.
Mimic: EQF profile (profile.FEATS) refit every day on the trailing N complete days ending D-2 (team PnL to D-2 is public by
the D-1 gate), ridge-shrunk; Delta = alpha * (fitted EQF q minus its 'us' term) [mimicX] or alpha*(fitted q - q_us) [blend].
  .venv/bin/python -I research/opp180_els/mimic.py > research/opp180_els/out_mimic.txt
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prof as P  # noqa: E402
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_els"
CAP = 180.0; R3 = "2026-11-23"

F = P.F.copy()
G = F.dropna(subset=["y"]); ok = G.groupby("day").y.count() == 24
F = F[F.day.isin(ok[ok].index)].reset_index(drop=True)
F["scale"] = CAP / F.cap
# base book: r3 = our logged net (live record); hist = proxy of the CURRENT live book (live180_incr.book with jump 80/40,
# no buy block), so hist is scored at 180 MW the way live180_incr scored it.
sys.path.insert(0, str(ROOT / "research/live180_incr"))
import incr  # noqa: E402
_m = incr.load(); _m = _m[_m.per == "pre"].copy()
_m["B0"] = incr.book(_m, nobuy=False, jump_day=80.0, jump_night=40.0)
F = F.merge(_m[["day", "h", "B0"]], on=["day", "h"], how="left")
F = F[(F.day >= R3) | F.B0.notna()].reset_index(drop=True)
F["qu"] = np.where(F.day >= R3, F.q_us, F.B0)  # base book
F["qlog"] = F.q_us                               # logged own net (its impact is in y)
T = pd.read_parquet(D / "teams.parquet")
W = T.pivot_table(index="day", columns="team", values="pnl"); capd = T.groupby("day").cap.first()
X = P.design(F, P.FEATS)

def tstat(x):
    x = np.asarray(x, float); return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))

def score(delta, K, name):
    d = F.assign(dl=np.clip(F.qu + delta, -CAP, CAP) - F.qu)
    d["pnl"] = d.dl * (d.y + K * d.qlog) - K * ((d.qu + d.dl) ** 2 - d.qu ** 2)
    day = d.groupby("day").pnl.sum(); day = day[(day.index >= "2025-07-31")]
    out = {}
    for per, s in [("hist", day[day.index < R3]), ("live", day[day.index >= R3])]:
        s = s[s.index.isin(W.index)] if per == "live" else s
        out[per] = (s.mean(), tstat(s), s.drop(s.abs().nlargest(0).index).mean(), s.drop(s.nlargest(5).index).mean(), len(s))
    zB = (out["hist"][1] + out["live"][1]) / np.sqrt(2)
    tierA = out["hist"][1] >= 2 and out["live"][0] >= 0 and out["live"][3] > 0
    tierB = np.sign(out["hist"][0]) == np.sign(out["live"][0]) and zB >= 2
    mm = day[day.index >= R3].groupby(day[day.index >= R3].index.str[:7]).mean()
    print(f"{name:34s} K={K:.4f} hist {out['hist'][0]:7.0f} ({out['hist'][1]:5.2f}) n{out['hist'][4]} | live {out['live'][0]:7.0f} "
          f"({out['live'][1]:5.2f}) exT5 {out['live'][3]:7.0f} n{out['live'][4]} | zB {zB:5.2f} {'A' if tierA else ('B' if tierB else '-')}"
          f" | months " + " ".join(f"{v/1000:+.1f}" for v in mm.values))
    return out, zB

def mimic(team, N=60, lam=0.5, excl_us=True):
    """Rolling refit; returns q_hat (hourly MW at the team's cap) aligned with F."""
    days = sorted(F.day.unique()); qh = np.zeros(len(F)); feats = P.FEATS
    Xa = X.reindex(days); ya = W.reindex(days)[team]
    Fi = F.set_index("day")
    for i, d in enumerate(days):
        dd = pd.Timestamp(d); lo, hi = (dd - pd.Timedelta(days=N + 2)).strftime("%Y-%m-%d"), (dd - pd.Timedelta(days=2)).strftime("%Y-%m-%d")
        tr = [x for x in days if lo <= x <= hi and np.isfinite(ya.get(x, np.nan)) and capd.get(x) == capd.get(d)]
        if len(tr) < 30: continue
        A = Xa.loc[tr].values; y = ya.loc[tr].values
        R = lam * np.diag(np.diag(A.T @ A)) ; b = np.linalg.solve(A.T @ A + R, A.T @ y)
        rows = np.where(F.day.values == d)[0]
        Fd = F.iloc[rows][feats].fillna(0).to_numpy(copy=True)
        if excl_us: Fd[:, feats.index("us")] = 0.0
        qh[rows] = Fd @ b
    return qh

if __name__ == "__main__":
    res = []
    print("== single-factor increments suggested by the EQF decode (MW per unit, on top of logged book)")
    singles = {"dev fade -10 MW per 10 EUR": -1.0 * F.dev.fillna(0),
               "dev fade -20 MW per 10 EUR": -2.0 * F.dev.fillna(0),
               "load shape +10 MW/GW": 10 * F.load_sh,
               "load shape +20 MW/GW": 20 * F.load_sh,
               "evening 16-20 short 30 MW": -30.0 * F.h.between(16, 20),
               "solar shape -10 MW/GW": -10 * F.solar_sh,
               "wind jump fade -20 MW/z": -20 * F.zw}
    for K in (0.0195, 0.03):
        for n, dl in singles.items():
            o, z = score(dl.values, K, n); res.append((n, K, o, z))
        print()
    print("== leader-mimic (EQF rolling profile, N days, ridge lam), alpha scales the mimic")
    for team in ("Els Quantre Fantàstics", "Meow"):
        for N in (60, 120):
            for excl in (True, False):
                qh = mimic(team, N=N, excl_us=excl) * F.scale.values
                for a in (0.25, 0.5):
                    dl = a * qh if excl else a * (qh - F.qu.values)
                    for K in (0.0195, 0.03):
                        tag = f"{team[:4]} N{N} {'nonUS' if excl else 'blend'} a{a}"
                        o, z = score(dl, K, tag); res.append((tag, K, o, z))
    pd.DataFrame([(n, K, *o['hist'][:2], *o['live'][:2], o['live'][3], z) for n, K, o, z in res],
                 columns=["cand", "K", "hist_eur_d", "hist_t", "live_eur_d", "live_t", "live_ex_top5", "zB"]).to_csv(
        Path(__file__).parent / "out_mimic.csv", index=False)
