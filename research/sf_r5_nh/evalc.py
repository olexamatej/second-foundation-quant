"""Stage 2: re-clear live H13 (baseline) vs Ŝ_eff variants on the live base curves (out/hours_base.pkl from prep.py).
net_hat ridges are fitted on the training fold only; every input is known at the gate D−1 12:00 UTC:
Ŝ, net(D−1, same hour) and daymean net(D−1) from the D−1 curve (released while round D is open, latency_probe.py),
recent_y12 = mean spread D−1 00..11 UTC. Output: out_eval.txt (stdout) and out/hourly_*.parquet.
Run: .venv/bin/python -I research/sf_r5_nh/evalc.py
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2rs as rs  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
LO, HI = -500.0, 4000.0
KS = (0.0087, 0.02, 0.028)
recs = pickle.load(open(OUT / "hours_base.pkl", "rb"))
H = pd.DataFrame([{k: v for k, v in r.items() if k not in ("p", "S", "D")} for r in recs]).set_index("t")
rebuild = pd.read_csv(OUT / "check_rebuild.csv")
H["exact"] = (rebuild.max_px_err < 0.02).to_numpy()

# ---- features (gate-legal) ----
sh = pd.read_parquet(OUT / "shat_full.parquet").set_index("delivery_utc")
cr = pd.read_parquet(OUT / "hours.parquet")
cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
net = cr.net
day = H.index.floor("D")
H["net"] = net.reindex(H.index).to_numpy()
H["net_l1"] = net.reindex(H.index - pd.Timedelta(days=1)).to_numpy()
dm = net.groupby(net.index.floor("D")).mean()
H["net_dm1"] = (day - pd.Timedelta(days=1)).map(dm).to_numpy()
sp = sh.spread.dropna()
y12 = sp[sp.index.hour < 12].groupby(sp[sp.index.hour < 12].index.floor("D")).mean()
H["ry12"] = (day - pd.Timedelta(days=1)).map(y12).to_numpy()
H["spread"] = sh.spread.reindex(H.index).to_numpy()
H = H.dropna(subset=["net", "net_l1", "net_dm1", "ry12", "spread"])
recs = [r for r in recs if r["t"] in H.index]
print(f"coverage: {len(H)} hours, {H.day.nunique()} days, {H.day.min()}..{H.day.max()}; rebuild-exact share {H.exact.mean():.3f}")

FEATS = {"S+lag": ["s", "net_l1", "net_dm1", "ry12"], "S": ["s"], "lag": ["net_l1", "net_dm1", "ry12"]}


def X(g, cols):
    return np.column_stack([np.ones(len(g))] + [g[c].to_numpy(float) for c in cols])


def ridge(A, y, lam=1.0):
    return np.linalg.solve(A.T @ A + lam * np.diag(np.r_[0, np.ones(A.shape[1] - 1)]), A.T @ y)


# ---- re-clear engine ----
def run(s_vec, weak=13.0):
    """Hourly PnL (3 K_self) of the H13 ladder built from s_vec on each hour's base curve."""
    rs.WEAK_S = weak
    out = np.zeros((len(recs), len(KS))); net_alt = np.zeros(len(recs))
    for j, (r, s) in enumerate(zip(recs, s_vec)):
        if not np.isfinite(s) or s == 0:
            continue
        bk = rs.ladder(float(s), r["d"], 60.0, 10, LO, HI)
        if not bk:
            continue
        _, pb, fb = clear_book(r["p"], r["S"], r["D"], bk)
        n = float(sum(f if o[0] == "buy" else -f for o, f in zip(bk, fb)))
        net_alt[j] = n
        for i, k in enumerate(KS):
            out[j, i] = n * (r["real"] - k * (n - r["net_act"]) - pb)
    return pd.DataFrame(out, index=H.index, columns=[f"K{k}" for k in KS]), net_alt


def stats(dh, mask=None, col="K0.02"):
    x = dh[col] if mask is None else dh[col][mask]
    d = x.groupby(x.index.floor("D")).sum()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if d.std() > 0 else np.nan
    ex5 = d.drop(d.nlargest(5).index).sum()
    mo = d.groupby(d.index.strftime("%Y-%m")).sum()
    return dict(n=len(d), mean=d.mean(), t=t, ex5=ex5, tot=d.sum(), mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()))


def fmt(st):
    return f"{st['mean']:+6.0f}/d t {st['t']:+5.2f} ex5 {st['ex5']/1e3:+6.0f}k tot {st['tot']/1e3:+6.0f}k mo +{st['mpos']}/−{st['mneg']} (n {st['n']})"


base, net_base = run(H.s.to_numpy())
print("baseline H13 (re-cleared) per K:", {c: f"{base[c].groupby(base.index.floor('D')).sum().mean():+.0f}/d" for c in base})
real_pnl = None
FOLDS = {"F1 fit 07-31..10-31 → test 11-01..": ("2025-07-31", "2025-11-01", "2025-11-01", "2099"),
         "F2 fit 11-01.. → test 07-31..10-31": ("2025-11-01", "2099", "2025-07-31", "2025-11-01"),
         "F3 fit ..12-31 → test 01-01..": ("2025-07-31", "2026-01-01", "2026-01-01", "2099")}

summary = []
for fname, (a0, a1, b0, b1) in FOLDS.items():
    tr = H[(H.index >= a0) & (H.index < a1)]
    te_mask = (H.index >= b0) & (H.index < b1)
    print(f"\n=== {fname}: train {tr.day.nunique()} d, test {H[te_mask].day.nunique()} d ===")
    variants = {}
    for fs in ["S+lag", "S", "lag"]:
        b = ridge(X(tr, FEATS[fs]), tr.net.to_numpy())
        nh = X(H, FEATS[fs]) @ b
        r2 = 1 - ((H.net[te_mask] - nh[te_mask]) ** 2).mean() / H.net[te_mask].var()
        print(f"net~{fs}: coef {np.round(b, 2)} R2 oos {r2:.2f}")
        for c in ([0.02, 0.029, 0.04] if fs == "S+lag" else [0.029]):
            variants[f"net~{fs} c={c}"] = H.s.to_numpy() - c * nh
        if fs == "S+lag":
            nh_main = nh
    # controls (all from train-fold quantities)
    eff_tr = (H.s.to_numpy() - 0.029 * nh_main)[(H.index >= a0) & (H.index < a1)]
    shift = float(np.mean(eff_tr - tr.s.to_numpy()))
    variants[f"CTL const shift {shift:+.2f}"] = H.s.to_numpy() + shift
    shift_te = float(np.mean((H.s.to_numpy() - 0.029 * nh_main)[te_mask] - H.s.to_numpy()[te_mask]))
    variants[f"CTL const shift(test-mean, oracle) {shift_te:+.2f}"] = H.s.to_numpy() + shift_te
    bS = ridge(X(tr, ["s"]), tr.net.to_numpy())
    alpha = 0.029 * bS[1]
    variants[f"SHRINK α={alpha:.2f}"] = (1 - alpha) * H.s.to_numpy()
    for kk, v in variants.items():
        dh, na = run(v)
        dh = dh - base
        flips = (np.sign(v) != np.sign(H.s.to_numpy()))[te_mask].mean()
        line = " | ".join(f"K{k}: " + fmt(stats(dh[te_mask], col=f"K{k}")) for k in KS)
        print(f"{kk:42s} flips {flips:.2f} || {line}")
        summary.append(dict(fold=fname[:2], var=kk, **{f"t_{k}": stats(dh[te_mask], col=f"K{k}")["t"] for k in KS},
                            **{f"mean_{k}": stats(dh[te_mask], col=f"K{k}")["mean"] for k in KS},
                            **{f"ex5_{k}": stats(dh[te_mask], col=f"K{k}")["ex5"] for k in KS}))
        if kk == "net~S+lag c=0.029":
            dh.assign(flip=(np.sign(v) != np.sign(H.s.to_numpy())), cand_long=v > 0, s=H.s, eff=v, test=te_mask,
                      net=H.net, nh=nh_main, exact=H.exact).to_parquet(OUT / f"hourly_{fname[:2]}.parquet")
            # decomposition (K 0.02): flipped vs same-sign hours, long vs short (candidate side)
            m = pd.Series(te_mask, index=H.index)
            fl = pd.Series(np.sign(v) != np.sign(H.s.to_numpy()), index=H.index)
            lg = pd.Series(v > 0, index=H.index)
            for nm, mk in [("flipped", fl), ("same-sign(size)", ~fl), ("cand long", lg), ("cand short", ~lg),
                           ("flip→long", fl & lg), ("flip→short", fl & ~lg), ("rebuild-exact hours only", pd.Series(H.exact.to_numpy(), index=H.index))]:
                x = dh["K0.02"].where(m & mk, 0.0)
                print(f"    decomp {nm:26s} share-of-hours {(m & mk).sum() / m.sum():.2f}: " + fmt(stats(pd.DataFrame({'K0.02': x}))))
pd.DataFrame(summary).to_csv(OUT / "summary.csv", index=False)
