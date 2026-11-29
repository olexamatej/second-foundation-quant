"""Task 2/3: gate-legal candidates on live 60 MW, sign/size proxy on our actual fills.
PnL proxy per hour = q*spread, q = our logged net fill (H13 book as traded); alternatives change sign/size of q.
Ignores the DA re-clear (own impact ~0.3-0.5k/day per sf_r2_k1) -> labelled PROXY.
Walk-forward: fit on A=07-31..10-31, test on B=11-01..02-17, and reverse.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from build import own_fills
from analyse import panel, ols, fmt
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
own = own_fills()
s = pd.read_parquet(ROOT / "data/shat_full.parquet"); s["day"] = s.day.astype(str); s["hour"] = pd.to_datetime(s.delivery_utc).dt.hour
s = s[s.day >= "2025-07-31"].copy()
s["q"] = [own[d][h] if d in own else np.nan for d, h in zip(s.day, s.hour)]
s = s.dropna(subset=["q", "spread", "s_final"]).rename(columns={"s_final": "S"})
cr = pd.read_parquet(OUT / "hours.parquet")[["day", "hour", "crowd"]]
cr["day"] = (pd.to_datetime(cr.day) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")  # crowd of D-1, released at D-1 12:00 = gate of D
s = s.merge(cr.rename(columns={"crowd": "cr1"}), on=["day", "hour"], how="left")
s["half"] = np.where(s.day <= "2025-10-31", "A", "B")
s["dm"] = s.groupby("day").S.transform("mean")
L = [f"live 60MW proxy sample: {s.day.nunique()} days {s.day.min()}..{s.day.max()}  (A {s[s.half=='A'].day.nunique()}, B {s[s.half=='B'].day.nunique()}); cr1 available {s.cr1.notna().mean():.2f}"]
# crowd tercile check: day edge by crowd-on-our-side within phase (does edge return when crowd is against us?)
p = panel().dropna(subset=["S", "spread"]); p = p[p.phase == "60MW"]
p["edge"] = p.sg * p.spread
p["ab"] = pd.cut(p.S.abs(), [0, 10, 25, 1e9], labels=["<10", "10-25", "25+"], right=False)
p["ct"] = p.groupby("ab", observed=True).oth_sgS.transform(lambda x: pd.qcut(x, 3, labels=["against/low", "mid", "with/high"]))
L.append("\n60MW hourly edge sign(S)*spread by |S| x tercile of crowd-on-our-side (impact predicts edge falls left->right):")
L.append(p.pivot_table(index="ab", columns="ct", values="edge", aggfunc="mean", observed=True).round(2).to_string())
L.append(p.pivot_table(index="ab", columns="ct", values="oth_sgS", aggfunc="mean", observed=True).round(0).to_string())

def stat(dlt):
    dd = dlt.groupby(level=0).sum() if False else dlt
    n = len(dd); m = dd.mean(); t = m / (dd.std(ddof=1) / np.sqrt(n)) if n > 2 else np.nan
    ex = dd.sort_values().iloc[:-5].mean() if n > 6 else np.nan
    return n, m, t, ex

def daily(q):
    return (q * s.spread).groupby(s.day).sum()

base = daily(s.q)
def report(name, qalt, fit_note=""):
    dl = daily(qalt) - base
    out = [name]
    for hf in ["A", "B"]:
        x = dl[dl.index.isin(s[s.half == hf].day)]
        n, m, t, ex = stat(x)
        out.append(f"{hf}: {m:+.0f}/d t {t:+.2f} ex5 {ex:+.0f}")
    n, m, t, ex = stat(dl); out.append(f"all: {m:+.0f}/d t {t:+.2f} ex5 {ex:+.0f} {fit_note}")
    L.append("  ".join(out))
L.append(f"\nbase (actual book) proxy: A {base[base.index<='2025-10-31'].mean():+.0f}/d  B {base[base.index>'2025-10-31'].mean():+.0f}/d")
L.append("\nIn-sample grid (both halves shown; deltas vs actual, EUR/day):")
aS = s.S.abs()
for thr in [6, 10, 13, 15]:
    report(f"cut |S|<{thr}", np.where(aS < thr, 0, s.q))
    report(f"flip |S|<{thr}", np.where(aS < thr, -s.q, s.q))
    report(f"half |S|<{thr}", np.where(aS < thr, 0.5 * s.q, s.q))
for a in [0.0, 0.5]:
    Sp = a * s.dm + (s.S - s.dm)
    report(f"level shrink a={a}", np.where(np.sign(Sp) == np.sign(s.S), s.q, -s.q))
report("flip all", -s.q)
# Walk-forward crowd-adjusted S: S_eff = S - K*crowd_hat, crowd_hat = c0 + c1*S + c2*cr1 (fit on train), K from day-level spread ~ S + crowd_hat
L.append("\nWalk-forward S_eff = S + K^*crowd_hat (K^<0 under hypothesis) (crowd_hat from S and crowd(D-1); K^ fit on train half, day level):")
c = pd.read_parquet(OUT / "hours.parquet")[["day", "hour", "crowd"]]
s2 = s.merge(c, on=["day", "hour"], how="left")
qalt = s.q.copy()
for tr, te in [("A", "B"), ("B", "A")]:
    g = s2[(s2.half == tr)].dropna(subset=["crowd", "cr1"])
    X = np.column_stack([np.ones(len(g)), g.S, g.cr1]); co = np.linalg.lstsq(X, g.crowd, rcond=None)[0]
    s2["ch"] = co[0] + co[1] * s2.S + co[2] * s2.cr1.fillna(0)
    gd = s2[s2.half == tr].groupby("day")[["spread", "S", "ch"]].mean().reset_index()
    m = ols("spread ~ S + ch", gd, hc=True); K = m.params["ch"]
    mh = ols("spread ~ S + ch + C(day)", s2[s2.half == tr]); Kh = mh.params["ch"]
    for KK, lab in [(K, "dayK"), (Kh, "hourK"), (-0.02, "K=-0.02 fixed")]:
        Se = s2.S + KK * s2.ch  # spread = b*S + K*crowd, K<0 under the hypothesis -> remove expected impact
        qa = np.where(np.sign(Se) == np.sign(s2.S), s2.q, -s2.q)
        dl = daily(pd.Series(qa, index=s.index)) - base
        x = dl[dl.index.isin(s[s.half == te].day)]
        n, mm, t, ex = stat(x)
        flips = (np.sign(Se) != np.sign(s2.S))[s2.half == te].mean()
        L.append(f"train {tr} -> test {te}: {lab} K={KK:+.4f} (t {m.tvalues['ch'] if lab=='dayK' else mh.tvalues['ch'] if lab=='hourK' else float('nan'):+.1f}) crowd_hat coef S {co[1]:+.1f} cr1 {co[2]:+.2f}; OOS {mm:+.0f}/d t {t:+.2f} ex5 {ex:+.0f} n {n} flips {flips:.3f}")
txt = "\n".join(L); print(txt); (OUT / "cands.txt").write_text(txt)
