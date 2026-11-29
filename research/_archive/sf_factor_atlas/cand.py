"""Turn the stable atlas factors into Ŝ corrections and test them with the proxy PnL q·spread − 0.02q²,
q = sgn·min(60, |Ŝ'|/0.039) (sf60_refit/vs_live.py sizing), on history 2023-05..2024-12 and live 2025-01..2026-02-25.
Parameters are chosen on FIT = hist + L1 + L2 (≤ 2025-07-30) only; L3 and L4 are reported as OOS.
Corrections use fixed raw units (no future normalisation):
  wind : Ŝ' = Ŝ + a·(wind_da/load_da − 0.25)               (wind share of load, per 1.0)
  nld  : Ŝ' = Ŝ + a·netload_dev_day/1000                    (€/MWh per GW above the day's mean net load)
  drift: Ŝ' = Ŝ − a·S_drift                                  (scale the v2rb drift shift by 1−a)
  disagree: Ŝ' = Ŝ − a·1[sign Ŝ_imb ≠ sign(lag1+drift)]·(lag1+drift)   (drop lag1+drift when they fight the imbalance part)
  disshrink: Ŝ' = Ŝ·(1−a) on those disagree hours (smaller q there)
  loadf4: Ŝ' = Ŝ − a·(load_f4 − load_DA)/1000;  windf4f1: Ŝ' = Ŝ + a·(wind_f1 − wind_f4)/1000
  shrink_add: Ŝ' = Ŝ + walk-forward ridge r̂ on 7 stable factors only (S, S_drift, wind_share, netload_dev_day,
        solar_rev_f2, load_f4_m_da, load_f2_m_da), monthly expanding refit, times α.
-> out_cand.txt"""
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).parent
D = pd.read_parquet("/tmp/sfrefit2/atlas_frame.parquet")
ts = lambda a: pd.Timestamp(a, tz="UTC")
W = {"hist": (ts("2023-05-01"), ts("2025-01-01")), "hist550 23-07..": (ts("2023-07-01"), ts("2025-01-01")),
     "L1 25-01..03": (ts("2025-01-01"), ts("2025-04-01")), "L2 04..07-30": (ts("2025-04-01"), ts("2025-07-31")),
     "L3 07-31..10-31 OOS": (ts("2025-07-31"), ts("2025-11-01")), "L4 11-01.. OOS": (ts("2025-11-01"), ts("2027-01-01")),
     "live all": (ts("2025-01-01"), ts("2027-01-01")), "live OOS L3+L4": (ts("2025-07-31"), ts("2027-01-01"))}
FIT = (D.index < ts("2025-07-31"))
day = D.index.floor("D")


def pnl(S):
    q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039)
    return pd.Series(q * D.spread.to_numpy() - 0.02 * q * q, index=D.index).groupby(day).sum()


BASE = pnl(D.S.to_numpy())


def stats(d):
    d = d.dropna(); n = len(d)
    t = d.mean() / d.std() * np.sqrt(n) if n > 2 and d.std() > 0 else np.nan
    return n, d.sum() / 1e3, t, d.sort_values().iloc[:-5].sum() / 1e3


def report(name, Sp):
    d = pnl(Sp) - BASE
    out = {"cand": name}
    for k, (a, b) in W.items():
        x = d[(d.index >= a) & (d.index < b)]
        n, s, t, e5 = stats(x)
        out[k] = f"{s:+.0f}k t{t:+.2f} ex5 {e5:+.0f}k"
        out[k + "_t"] = t; out[k + "_s"] = s; out[k + "_e5"] = e5
    return out, d


ws = (D.wind_da / D.load_da - 0.25).to_numpy(); nld = (D.netload_dev_day / 1000).to_numpy(); sd_ = D.S_drift.to_numpy()
S = D.S.to_numpy()
dis = (np.sign(D.S_imb) != np.sign(D.S_lag1 + D.S_drift)).to_numpy().astype(int)
lf4 = (D.load_f4_m_da / 1000).fillna(0).to_numpy()             # GW, provider-4 load above the auction blend
w41 = ((D.wind_f1_m_da - D.wind_f4_m_da) / 1000).fillna(0).to_numpy()  # GW, wind f1 − f4 gap
GR = {"wind": (lambda a: S + a * ws, [2, 5, 10, 20, 40]),
      "nld": (lambda a: S - a * nld, [0.5, 1, 2, 4, 8]),
      "drift": (lambda a: S - a * sd_, [0.25, 0.5, 0.75, 1.0]),
      "disagree": (lambda a: S - a * dis * (D.S_lag1 + D.S_drift).to_numpy(), [0.5, 1.0]),
      "disshrink": (lambda a: S * np.where(dis == 1, 1 - a, 1), [0.5, 0.8, 0.95]),
      "loadf4": (lambda a: S - a * lf4, [1, 2, 5, 10]),
      "windf4f1": (lambda a: S + a * w41, [1, 2, 5, 10])}
lines = []
P = lambda *a: (print(*a), lines.append(" ".join(str(x) for x in a)))
P("share of hours with |Ŝ| < 2.34 (below the 60 MW cap):", round(float((np.abs(S) < 2.34).mean()), 3))
P("base proxy PnL k€: hist %.0f | live %.0f" % (BASE[BASE.index < ts("2025-01-01")].sum() / 1e3, BASE[BASE.index >= ts("2025-01-01")].sum() / 1e3))
res, best = [], {}
for name, (f, grid) in GR.items():
    fitv = []
    for a in grid:
        o, d = report(f"{name} a={a}", f(a)); res.append(o)
        fitv.append((d[d.index < ts("2025-07-31")].sum(), a))
    best[name] = max(fitv)[1]
    P(f"{name}: FIT-picked a = {best[name]}  (FIT Δ by a: " + ", ".join(f"{a}:{v/1e3:+.0f}k" for v, a in fitv) + ")")

# stable-factor walk-forward ridge
FX = ["S", "S_drift", "wind_share", "netload_dev_day", "solar_rev_f2", "load_f4_m_da", "load_f2_m_da"]
m = D.index.to_period("M"); months = sorted(m.unique()); rh = pd.Series(np.nan, index=D.index)
for i, mm in enumerate(months):
    if i < 6: continue
    tr, te = m < mm, m == mm
    X = D.loc[tr, FX]; mu, sd = X.mean(), X.std()
    Z = ((X - mu) / sd).fillna(0).to_numpy(); y = D.r[tr].to_numpy()
    beta = np.linalg.solve(Z.T @ Z + 0.05 * len(Z) * np.eye(len(FX)), Z.T @ (y - y.mean()))
    rh[te] = ((D.loc[te, FX] - mu) / sd).fillna(0).to_numpy() @ beta + y.mean()
P("ridge(7 stable) last β per sd:", dict(zip(FX, beta.round(2))))
fitv = []
for a in (0.25, 0.5, 1.0):
    Sp = S + a * rh.fillna(0).to_numpy()
    o, d = report(f"ridge7 α={a}", Sp); res.append(o); fitv.append((d[d.index < ts("2025-07-31")].sum(), a))
best["ridge7"] = max(fitv)[1]
P("ridge7 FIT Δ by α: " + ", ".join(f"{a}:{v/1e3:+.0f}k" for v, a in fitv))
R = pd.DataFrame(res).set_index("cand")
pd.set_option("display.width", 300); pd.set_option("display.max_colwidth", 40)
P("\nΔ vs live Ŝ (proxy PnL, daily paired): sum k€, daily t, ex-top-5 k€")
P(R[list(W)].to_string())

P("\nTier check (proxy both sides; t_hist = 2023-05..2024-12 history, t_live = all live 2025-01..2026-02-25):")
picks = {k: (f"ridge7 α={v}" if k == "ridge7" else f"{k} a={v}") for k, v in best.items()}
for k, c in picks.items():
    r = R.loc[c]
    th, tl = r["hist_t"], r["live all_t"]; z = (th + tl) / np.sqrt(2)
    worst = min(r[w + "_s"] / max(1, 1) for w in ("L1 25-01..03", "L2 04..07-30", "L3 07-31..10-31 OOS", "L4 11-01.. OOS"))
    A = th >= 2 and r["live all_s"] >= 0 and r["hist_e5"] > 0
    B = np.sign(th) == np.sign(tl) and z >= 2 and worst > -100
    P(f"  {c:16s} t_hist {th:+.2f} t_live {tl:+.2f} z {z:+.2f} | hist ex5 {r['hist_e5']:+.0f}k live ex5 {r['live all_e5']:+.0f}k | "
      f"OOS L3+L4 {r['live OOS L3+L4_s']:+.0f}k t {r['live OOS L3+L4_t']:+.2f} | worst live window {worst:+.0f}k | Tier A {A} | Tier B {B}")
(HERE / "out_cand.txt").write_text("\n".join(lines))
