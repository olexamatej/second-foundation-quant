"""Proxy PnL (sf60_refit/vs_live.py: q = sgn·min(60,|Ŝ|/0.039), pnl = q·spread − 0.02q²) of each stage-1 arm vs the
frozen live Ŝ_v2r (lag-1 overlay on; v2rb drift / wind-level / thermal-nuc / v2rs ladder NOT applied: 'raw'),
plus 'shift' = + v2rb drift shift (K 0.5, hl 10, min 5, cap 15) computed on each arm's own Ŝ history."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import _v2rb_core as cb

P = pd.read_parquet("/tmp/sfstage1/pred.parquet")
P = P[P.spread.notna()]
ARMS = [c[2:] for c in P.columns if c.startswith("s_h")]

# sanity: frozen reproduction vs logged live Ŝ_v2r
for log in ("/tmp/sfvm/v2rb_shat.jsonl", str(ROOT / "runs/live/v2rb_shat.jsonl")):
    lg = pd.DataFrame([json.loads(l) for l in open(log)]); lg["t"] = pd.to_datetime(lg.delivery_utc, utc=True)
    lg = lg.drop_duplicates("t", keep="last").set_index("t").s_hat
    j = lg.index.intersection(P.index)
    if len(j):
        print(f"sanity {Path(log).parent.name}: hours {len(j)} corr {np.corrcoef(P.s_frozen[j], lg[j])[0,1]:.4f} "
              f"max|Δ| {(P.s_frozen[j]-lg[j]).abs().max():.2e}")

sp = P.spread
spdf = sp.rename("spread").rename_axis("delivery_utc").reset_index()


def shifted(S):
    days = sorted(S.index.floor("D").unique())
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in days}
    return S + S.index.floor("D").map(sh).to_numpy()


def pnl(S):
    q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039)
    return (q * sp - 0.02 * q * q).groupby(sp.index.floor("D")).sum()


W = {"A 03-15..07-30": ("2025-03-15", "2025-07-31"), "B 07-31..09-30": ("2025-07-31", "2025-10-01"),
     "OOS 10-01..": ("2025-10-01", "2026-01-01")}
day = P.index.floor("D")


def stats(d, S, L, sel_h):
    x = d
    t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    we = x.index.day_of_week >= 5
    hit = lambda s: (np.sign(s[sel_h]) == np.sign(sp[sel_h])).mean()
    return {"days": len(x), "dk": x.sum() / 1e3, "t": t, "ex5": x.sort_values().iloc[:-5].sum() / 1e3,
            "wkday_k": x[~we].sum() / 1e3, "wkend_k": x[we].sum() / 1e3, "hit_arm": hit(S), "hit_frz": hit(L)}


pd.set_option("display.width", 250)
rows = []
for mode in ("raw", "shift"):
    L_S = P.s_frozen if mode == "raw" else shifted(P.s_frozen)
    L = pnl(L_S)
    for k in ARMS:
        S = P[f"s_{k}"] if mode == "raw" else shifted(P[f"s_{k}"])
        d = pnl(S) - L
        for w, (a, b) in W.items():
            sel = (d.index >= a) & (d.index < b)
            selh = (day >= a) & (day < b)
            rows.append({"mode": mode, "arm": k, "win": w, "frozen_k": L[sel].sum() / 1e3, **stats(d[sel], S, L_S, selh)})
R = pd.DataFrame(rows)
print(R.round(3).to_string(index=False))

# per-tech imbalance MAE (GW)
m = []
for w, (a, b) in W.items():
    selh = (day >= a) & (day < b)
    for tech in ("solar", "wind", "load"):
        r = {"win": w, "tech": tech, "frozen": (P[f"e_{tech}_frozen"] - P[f"E_{tech}"])[selh].abs().mean()}
        for k in ARMS:
            r[k] = (P[f"e_{tech}_{k}"] - P[f"E_{tech}"])[selh].abs().mean()
        m.append(r)
print("\nimbalance MAE (GW)\n" + pd.DataFrame(m).round(4).to_string(index=False))
