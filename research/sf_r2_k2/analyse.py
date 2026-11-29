"""Tables for README: history (out/kr*/), live re-clear (out/live.csv). .venv/bin/python -I research/sf_r2_k2/analyse.py"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
import sys; sys.path.insert(0, str(HERE))
import kbooks  # noqa: E402

B = kbooks.nm(kbooks.BASE, kbooks.BASE)
V = kbooks.CANDS[1:]


def st(x):
    x = x.dropna()
    t = x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else 0.0
    return dict(n=len(x), d=round(x.mean(), 1), t=round(t, 2), ex5=round(x.sort_values().iloc[:-5].mean(), 1) if len(x) > 5 else np.nan)


def fmt(s):
    return f"{s['d']:+.0f} ({s['t']:+.2f}) ex5 {s['ex5']:+.0f}"


print("== history 550 d, 60 MW/10, paired Δ vs H13 (ks=kp=0.0195), €/day (t) ex5 ==")
rows = {}
for k in ("0.0087", "0.02", "0.028"):
    o = HERE / "out" / f"kr{k}"
    a = pd.read_csv(o / f"{B}_60_10.csv").set_index("day").pnl
    h = pd.read_csv(o / "H13_60_10.csv").set_index("day").pnl
    assert (a - h).abs().max() < 1e-6, "kbooks base != books.H13"
    for v in V:
        x = pd.read_csv(o / f"{v}_60_10.csv").set_index("day").pnl - a
        s = st(x)
        rows.setdefault(v, {})[f"engK {k}"] = fmt(s)
        rows[v][f"t{k}"] = s["t"]
    rows.setdefault("base €/day", {})[f"engK {k}"] = f"{a.mean():.0f}"
H = pd.DataFrame(rows).T
print(H[[c for c in H.columns if c.startswith("engK")]].to_string())

R = pd.read_csv(HERE / "out" / "live.csv")
R["m"] = R.day.str[5:7].astype(int)
R["block"] = np.where(R.m.isin([8, 9, 10]), "Aug-Oct", np.where(R.m.isin([11, 12, 1]), "Nov-Jan", "other"))
print("\n== live re-clear, paired daily Δ vs H13 base, €/day (t) ex5; kr = realised self-impact ==")
out = []
for kr in ("0", "0.02"):
    D = R.groupby("day")[[f"{n}|{kr}" for n in kbooks.CANDS]].sum()
    D = D.sub(D[f"{B}|{kr}"], axis=0)
    meta = R.groupby("day").agg(phase=("phase", "first"), block=("block", "first"))
    for v in V:
        x = D[f"{v}|{kr}"]
        r = dict(kr=kr, var=v)
        r["all"] = fmt(st(x)); r["t_all"] = st(x)["t"]
        r["20MW"] = fmt(st(x[meta.phase == 20])); r["60MW"] = fmt(st(x[meta.phase == 60]))
        r["t60"] = st(x[meta.phase == 60])["t"]
        r["Aug-Oct"] = fmt(st(x[meta.block == "Aug-Oct"])); r["Nov-Jan"] = fmt(st(x[meta.block == "Nov-Jan"]))
        out.append(r)
L = pd.DataFrame(out)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 40)
print(L.drop(columns=["t_all", "t60"]).to_string(index=False))
base60 = R[R.phase == 60].groupby("day")[f"{B}|0"].sum().mean()
print(f"\nlive base H13 €/day: 60 MW {base60:.0f}, 20 MW {R[R.phase == 20].groupby('day')[f'{B}|0'].sum().mean():.0f}")

print("\n== combined z (tier B) = (t_hist@engK0.02 + t_live60@kr0)/sqrt2 ==")
for v in V:
    th = H.loc[v, "t0.02"]; tl = L[(L.kr == "0") & (L["var"] == v)].t60.iloc[0]
    print(f"{v:22s} t_hist {th:+.2f}  t_live60 {tl:+.2f}  z {(th + tl) / np.sqrt(2):+.2f}")

print("\n== size vs spacing: which hours change, live (all phases) ==")
for v in V:
    ks, kp = kbooks.parse(v)
    dq = (R[f"{v}|q"] - R[f"{B}|q"]).abs() > 1e-6
    dn = (R[f"{v}|net"] - R[f"{B}|net"]).abs() > 1e-6
    dp = R[f"{v}|0"] - R[f"{B}|0"]
    print(f"{v:22s} hours q changed {dq.mean():.1%}  fills changed {dn.mean():.1%}  "
          f"ΔPnL in q-changed hours {dp[dq].sum():+.0f} €  in other hours {dp[~dq].sum():+.0f} €")
print("\n|Ŝ| < 2·0.0195·cap (base ladder below cap): 60 MW", f"{(R[R.phase == 60].shat.abs() < 2.34).mean():.1%}",
      " 20 MW", f"{(R[R.phase == 20].shat.abs() < 0.78).mean():.1%}")
