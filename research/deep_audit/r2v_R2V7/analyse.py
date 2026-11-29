"""R2V7 analysis on /tmp/r2v_R2V7/hourly.parquet (from build.py). All candidates walk-forward (train on days < D).
Run: .venv/bin/python -I research/deep_audit/r2v_R2V7/analyse.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import K, run, recs  # noqa: E402

H = pd.read_parquet("/tmp/r2v_R2V7/hourly.parquet")
H["date"] = pd.to_datetime(H.day)
DAYS = sorted(H.day.unique())
MIN_TRAIN = 20
sg = np.sign(H.s.to_numpy())
ROWS = []


def pnl(n, g, crowd3=False):
    x = g - K * n * (n - H.net_act.to_numpy())
    if crowd3:
        x = x + 2.0 * n * H.residual.to_numpy()  # PROXY: residual triples at 180
    return x


def hac_t(d, L=5):
    x = d - d.mean(); n = len(x)
    v = x @ x / n
    for l in range(1, L + 1):
        v += 2 * (1 - l / (L + 1)) * (x[l:] @ x[:-l]) / n
    return d.mean() / np.sqrt(v / n)


def block(day):
    m = day.month
    return "Aug-Oct" if m in (7, 8, 9, 10) else "Nov-Jan" if m in (11, 12, 1) else "Feb-Apr" if m in (2, 3, 4) else "May-Jun"


def report(name, alt, base, mask=None):
    d = pd.Series(alt - base, H.index).groupby(H.day).sum()
    d.index = pd.to_datetime(d.index)
    bl = d.groupby(d.index.map(block)).sum()
    signs = "".join("+" if bl.get(b, 0) > 0 else "−" for b in ["Aug-Oct", "Nov-Jan", "Feb-Apr"])
    t = hac_t(d.to_numpy())
    row = dict(variant=name, mean=d.mean(), hac_t=t, total_k=d.sum() / 1e3, ex5_k=d.drop(d.nlargest(5).index).sum() / 1e3,
               pos=(d > 0).mean(), blocks=signs, blk_k="/".join(f"{bl.get(b,0)/1e3:+.0f}" for b in ["Aug-Oct", "Nov-Jan", "Feb-Apr"]),
               base_mean=pd.Series(base, H.index).groupby(H.day).sum().mean())
    ROWS.append(row)
    print(f"{name:42s} Δ {row['mean']:+7.0f}/d HAC t {t:+5.2f} tot {row['total_k']:+6.0f}k ex5 {row['ex5_k']:+6.0f}k "
          f"pos {row['pos']:.2f} blocks {signs} ({row['blk_k']}) | base {row['base_mean']:+.0f}/d", flush=True)
    return d


def wf_bucket_mask(hourly_pnl, edges, metric="pnl"):
    """Per day D: per-bucket mean of hourly PnL over days < D; size 1 if > 0 else 0 (full before MIN_TRAIN days)."""
    b = pd.cut(H.s.abs(), edges, labels=False, right=False).to_numpy()
    x = pd.Series(hourly_pnl, H.index)
    mask = np.ones(len(H))
    for i, d in enumerate(DAYS):
        if i < MIN_TRAIN:
            continue
        tr = (H.day < d).to_numpy(); te = (H.day == d).to_numpy()
        mu = x[tr].groupby(b[tr]).mean()
        for k in np.unique(b[te]):
            if k in mu.index and mu[k] <= 0:
                mask[te & (b == k)] = 0.0
    return mask


EDGES = [0, 2.3, 5, 15, 30, 1e9]
EDGES2 = [0, 5, 10, 15, 20, 30, 1e9]

if __name__ == "__main__":
    print(f"REPLAY {len(H)} hours, {H.day.nunique()} days {DAYS[0]}..{DAYS[-1]}, K {K}")
    base60 = pnl(H.n_b60.to_numpy(), H.g_b60.to_numpy())
    base180 = pnl(H.n_b180.to_numpy(), H.g_b180.to_numpy())
    base180c = pnl(H.n_b180.to_numpy(), H.g_b180.to_numpy(), crowd3=True)
    for nm, x in [("base60", base60), ("base180", base180), ("base180 crowd×3", base180c)]:
        d = pd.Series(x, H.index).groupby(H.day).sum()
        print(f"  {nm}: {d.mean():+.0f}/d HAC t {hac_t(d.to_numpy()):+.2f}")
    print("  180 vs 60 (no crowd scale):"); report("cap180 vs cap60", base180, base60)
    report("cap180 crowd×3 vs cap60", base180c, base60)

    # ---- in-sample bucket table (descriptive, not a test)
    print("\n[desc] per |Ŝ| bucket, per hour: sign·fund, sign·residual, base PnL €/h at 60/180/180c")
    bb = pd.cut(H.s.abs(), EDGES, right=False)
    print(pd.DataFrame({"fund": sg * H.fund, "res": sg * H.residual, "sp": sg * H.sp, "p60": base60, "p180": base180,
                        "p180c": base180c, "b": bb}).groupby("b", observed=True).agg(["mean"]).round(1).assign(
        n=bb.value_counts().sort_index().to_numpy()).to_string())

    # ---- (1) non-monotone bucket sizing, walk-forward
    print("\n[1] bucket gating (WF, zero size where trailing bucket mean PnL ≤ 0)")
    for nm, E in [("5 buckets", EDGES), ("6 buckets", EDGES2)]:
        m60 = wf_bucket_mask(base60, E)
        report(f"1 {nm} cap60", base60 * m60, base60)
        m180 = wf_bucket_mask(base180, E)
        report(f"1 {nm} cap180 (vs base180)", base180 * m180, base180)
        m180c = wf_bucket_mask(base180c, E)
        report(f"1 {nm} cap180 crowd×3 (vs base180c)", base180c * m180c, base180c)
        print(f"   share of hours sized (60/180/180c): {m60.mean():.2f}/{m180.mean():.2f}/{m180c.mean():.2f}")

    # ---- (2) residual forecast, walk-forward ridge
    print("\n[2] residual forecast (target sign(Ŝ)·residual; WF ridge on days < D)")
    a = H.s.abs().to_numpy()
    F = pd.DataFrame({"abs_s": a, "abs_s_sat": np.minimum(a, 30), "res_l2": sg * H.res_l2, "res_dm2": sg * H.res_dm2,
                      "net_l1": sg * H.net_l1 / 100, "crowd_l1": sg * H.crowd_l1 / 100,
                      "load_fc": H.load_fc / 1e4, **{f"h{h}": (H.hour >= h).astype(float) for h in (10, 16, 19)}}, index=H.index)
    y_res = (sg * H.residual).to_numpy(); y_fund = (sg * H.fund).to_numpy()
    ok = F.notna().all(axis=1).to_numpy()
    sets = {"abs_s only": ["abs_s", "abs_s_sat"], "all": list(F.columns), "lags only": ["res_l2", "res_dm2", "net_l1", "crowd_l1"]}
    pred = {}
    for nm, cols in sets.items():
        p = np.full(len(H), np.nan); pf = np.full(len(H), np.nan)
        for i, d in enumerate(DAYS):
            if i < MIN_TRAIN:
                continue
            tr = (H.day < d).to_numpy() & ok; te = (H.day == d).to_numpy() & ok
            X = np.column_stack([np.ones(tr.sum()), F.loc[tr, cols].to_numpy()])
            R = np.diag(np.r_[0, np.ones(len(cols))])
            b = np.linalg.solve(X.T @ X + R, X.T @ y_res[tr])
            bf = np.linalg.solve(X.T @ X + R, X.T @ y_fund[tr])
            Xt = np.column_stack([np.ones(te.sum()), F.loc[te, cols].to_numpy()])
            p[te] = Xt @ b; pf[te] = Xt @ bf
        e = np.isfinite(p)
        r2 = 1 - np.sum((y_res[e] - p[e]) ** 2) / np.sum((y_res[e] - y_res[e].mean()) ** 2)
        # incremental: does it beat the |Ŝ|-only forecast?
        pred[nm] = (p, pf)
        print(f"  {nm:12s} OOS R² {r2:+.3f} corr {np.corrcoef(y_res[e], p[e])[0,1]:+.3f} | net-edge corr "
              f"{np.corrcoef(y_res[e] + y_fund[e], p[e] + pf[e])[0,1]:+.3f} n {e.sum()}")
    p0 = pred["abs_s only"][0]; p1 = pred["all"][0]; e = np.isfinite(p0) & np.isfinite(p1)
    r = y_res[e] - p0[e]
    print(f"  incremental: corr(res − pred_|Ŝ|, pred_all − pred_|Ŝ|) {np.corrcoef(r, p1[e]-p0[e])[0,1]:+.3f}")
    # univariate within-|Ŝ|-bucket checks (each feature on the |Ŝ|-only residual)
    for c in ["res_l2", "res_dm2", "net_l1", "crowd_l1", "load_fc"]:
        z = F[c].to_numpy(); m = e & np.isfinite(z)
        print(f"    corr(res − pred_|Ŝ|, {c}) {np.corrcoef((y_res - p0)[m], z[m])[0,1]:+.3f}")

    for nm in ["abs_s only", "all"]:
        pr, pf = pred[nm]
        net_edge = np.where(np.isfinite(pr), pr + pf, np.nan)  # signed in the sign(Ŝ) frame
        s_net = np.where(np.isfinite(net_edge), sg * net_edge, H.s.to_numpy())
        # 2a: size on Ŝ_net through the live ladder (sign and magnitude)
        for cap, base, c3 in [(60.0, base60, False), (180.0, base180, False), (180.0, base180c, True)]:
            n, g = run(s_net, cap)
            report(f"2a Ŝ_net[{nm}] cap{cap:g}{' crowd×3' if c3 else ''}", pnl(n, g, c3), base)
        # 2b: gate the live book: full where net_edge > 0, zero otherwise
        gate = np.where(np.isfinite(net_edge), (net_edge > 0).astype(float), 1.0)
        print(f"   [{nm}] share hours net_edge ≤ 0 (contrarian set): {(net_edge[np.isfinite(net_edge)] <= 0).mean():.3f}")
        report(f"2b gate net_edge>0 [{nm}] cap60", base60 * gate, base60)
        report(f"2b gate net_edge>0 [{nm}] cap180", base180 * gate, base180)
        report(f"2b gate net_edge>0 [{nm}] cap180 crowd×3", base180c * gate, base180c)
        # (3) contrarian: flip the live book where predicted residual exceeds the fundamentals edge
        flip = np.isfinite(net_edge) & (net_edge < 0)
        s_fl = np.where(flip, -H.s.to_numpy(), H.s.to_numpy())
        for cap, base, c3 in [(60.0, base60, False), (180.0, base180, False), (180.0, base180c, True)]:
            n, g = run(s_fl, cap)
            alt = pnl(n, g, c3)
            report(f"3 flip [{nm}] cap{cap:g}{' crowd×3' if c3 else ''}", alt, base)
            print(f"     flipped hours {flip.sum()} ({flip.mean():.3f}); PnL on flipped hours alt {alt[flip].sum()/1e3:+.0f}k vs base {base[flip].sum()/1e3:+.0f}k")

    # ---- (4) order shape: aggressive share FRAC and offset OFF
    print("\n[4] order shape (live FRAC 0.5, OFF 20; H13 WEAK_OFF 10 for |Ŝ|<13)")
    for fr in (0.0, 0.3, 0.7, 1.0):
        for cap, base in [(60, base60), (180, base180)]:
            report(f"4 FRAC {fr} cap{cap}", pnl(H[f"n_f{fr}_{cap}"].to_numpy(), H[f"g_f{fr}_{cap}"].to_numpy()), base)
    for of in (10, 40):
        report(f"4 OFF {of} cap60", pnl(H[f"n_o{of}_60"].to_numpy(), H[f"g_o{of}_60"].to_numpy()), base60)
    # conditional: more passive only when the crowd is (predicted) on our side: sign(net D−1 same hour) == sign(Ŝ)
    agree = (np.sign(H.net_l1.fillna(0).to_numpy()) == sg)
    print(f"   crowd-agree share (D−1 net, same hour): {agree.mean():.2f}")
    for fr in (0.0, 0.3):
        for cap, base in [(60, base60), (180, base180)]:
            n = np.where(agree, H[f"n_f{fr}_{cap}"], H[f"n_b{cap}"]); g = np.where(agree, H[f"g_f{fr}_{cap}"], H[f"g_b{cap}"])
            report(f"4 FRAC {fr} if crowd agrees cap{cap}", pnl(n, g), base)
            n = np.where(~agree, H[f"n_f{fr}_{cap}"], H[f"n_b{cap}"]); g = np.where(~agree, H[f"g_f{fr}_{cap}"], H[f"g_b{cap}"])
            report(f"4 FRAC {fr} if crowd disagrees cap{cap}", pnl(n, g), base)
    pd.DataFrame(ROWS).to_csv("/tmp/r2v_R2V7/results.csv", index=False)
    print(f"\nvariants reported: {len(ROWS)}")
