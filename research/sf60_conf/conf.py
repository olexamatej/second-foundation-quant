"""Confidence-scaled sizing of v2rs @60 MW (see PREREG.md).
  nice -n 19 uv run python -I research/sf60_conf/conf.py hist --out research/sf60_conf/out
  nice -n 19 uv run python -I research/sf60_conf/conf.py live
"""
from __future__ import annotations
import importlib.util, json, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/crowd180"))
_spec = importlib.util.spec_from_file_location("leaders60_bt", ROOT / "research/leaders60/bt.py")
L = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(L)
VARIANTS = ["confd", "confh", "coh0.3", "coh0.5", "cohlin", "asym0.5", "asym0.75"]


def multipliers(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """df: day (Timestamp midnight), hour, s, spread (NaN allowed). Returns variant -> m per row."""
    df = df.reset_index(drop=True)
    days = sorted(df.day.unique())
    r = (df.spread - df.s)
    dr = df.assign(r=r)
    byday = {d: g for d, g in dr.groupby("day")}
    out = {}
    # confd / confh
    sig_d, sig_h = {}, {}
    for d in days:
        win = [x for x in days if d - pd.Timedelta(days=31) <= x <= d - pd.Timedelta(days=2)]
        w = pd.concat([byday[x] for x in win]) if win else dr.iloc[:0]
        w = w[w.r.notna()]
        sig_d[d] = w.r.std() if w.day.nunique() >= 10 else np.nan
        hs = w.groupby("hour").r.agg(["std", "count"])
        sig_h[d] = {h: (hs.loc[h, "std"] if h in hs.index and hs.loc[h, "count"] >= 10 else np.nan) for h in range(24)}
    def ref_of(series_by_day, d):
        prev = [series_by_day[x] for x in days if d - pd.Timedelta(days=365) <= x < d and np.isfinite(series_by_day[x])]
        return np.median(prev) if len(prev) >= 20 else np.nan
    md = {}
    for d in days:
        ref = ref_of(sig_d, d)
        md[d] = float(np.clip(ref / sig_d[d], 0.25, 2)) if np.isfinite(ref) and np.isfinite(sig_d[d]) else 1.0
    out["confd"] = df.day.map(md).to_numpy()
    mh = {}
    for h in range(24):
        sh = {d: sig_h[d][h] for d in days}
        for d in days:
            ref = ref_of(sh, d)
            mh[(d, h)] = float(np.clip(ref / sh[d], 0.25, 2)) if np.isfinite(ref) and np.isfinite(sh[d]) else 1.0
    out["confh"] = np.array([mh[(d, h)] for d, h in zip(df.day, df.hour)])
    # coherence
    g = df.groupby("day").s
    c = (g.sum().abs() / g.apply(lambda x: x.abs().sum()).replace(0, np.nan)).fillna(1.0)
    cc = df.day.map(c).to_numpy()
    out["coh0.3"] = np.where(cc < 0.3, 0.5, 1.0)
    out["coh0.5"] = np.where(cc < 0.5, 0.5, 1.0)
    out["cohlin"] = 0.5 + 0.5 * cc
    # asym
    dm = dr.groupby("day").spread.mean()
    reg = {}
    for d in days:
        w = dm[(dm.index >= d - pd.Timedelta(days=11)) & (dm.index <= d - pd.Timedelta(days=2))].dropna()
        reg[d] = len(w) >= 5 and w.mean() > 0
    rg = df.day.map(reg).to_numpy().astype(bool)
    for f in (0.5, 0.75):
        out[f"asym{f:g}"] = np.where(rg & (df.s.to_numpy() < 0), f, 1.0)
    return out


def book(s, d, cap, n, m):
    lo, hi = -500.0, 4000.0
    q = min(cap, m * abs(s) / (2 * L.K0))
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or q <= 0:
        return []
    na = max(1, round(n * 0.5))
    return L.tranches(s, d, q * 0.5, na, lo, hi, off=20.0) + L.tranches(s, d, q * 0.5, n - na, lo, hi)


_G = {}
def _init(rec, px, curves, kreal):
    _G.update(rec=rec, px=px, curves=curves, kreal=kreal)


def settle(name):
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    col = rec["m_" + name].to_numpy() if name != "base" else np.ones(len(rec))
    out = []
    for day, g in rec.groupby("day", sort=True):
        pnl = 0.0
        for i, r in zip(g.index, g.itertuples(index=False)):
            t = r.delivery_utc; cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            ob = book(r.s_hat, r.d_hat + r.shift, 60.0, 10, col[i])
            if not ob:
                continue
            base, p, fills = L.clear_book(*cv, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            pnl += net * (pr["realised"] - _G["kreal"] * net - (pr["da"] + (p - base)))
        out.append({"day": day, "pnl": pnl})
    return name, pd.DataFrame(out)


def stats(dd: pd.Series) -> dict:
    n = len(dd); t = dd.mean() / (dd.std(ddof=1) / np.sqrt(n)) if dd.std() > 0 else 0.0
    x = dd.drop(dd.nlargest(5).index)
    return {"days": n, "delta_k": round(dd.sum() / 1e3, 1), "t": round(t, 2), "ex_top5_k": round(x.sum() / 1e3, 1)}


def hist(outdir: Path):
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = L.bk.newest_archive(L.bk.DEFAULT_HISTORY)
    prices = L.bk.load_prices(archive)
    curves = L.load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    px = prices.set_index("delivery_utc")
    rec["day"] = rec["delivery_utc"].dt.strftime("%Y-%m-%d")
    sp = px["spread"].reindex(rec.delivery_utc).to_numpy()
    df = pd.DataFrame({"day": pd.to_datetime(rec.day), "hour": rec.delivery_utc.dt.hour, "s": rec.s_hat, "spread": sp})
    M = multipliers(df)
    for k, v in M.items():
        rec["m_" + k] = v
        print(k, "mean m", round(float(np.mean(v)), 3), flush=True)
    outdir.mkdir(parents=True, exist_ok=True)
    res = {}
    with Pool(8, initializer=_init, initargs=(rec, px, curves, 0.0195)) as pool:
        for name, d in pool.imap_unordered(settle, ["base"] + VARIANTS):
            d.to_csv(outdir / f"{name}_60.csv", index=False); res[name] = d.set_index("day").pnl
            print(name, round(d.pnl.sum()), flush=True)
    for v in VARIANTS:
        print(json.dumps({"set": "hist", "variant": v, **stats(res[v] - res["base"])}), flush=True)


def live():
    sys.argv = [sys.argv[0], "/tmp/sflevel"]
    spec = importlib.util.spec_from_file_location("lvl", ROOT / "research/sf60_level/level.py")
    lv = importlib.util.module_from_spec(spec); spec.loader.exec_module(lv)
    df = lv.live().dropna(subset=["s"]).reset_index(drop=True)
    df["day"] = df.day.dt.tz_localize(None)
    M = multipliers(df)
    K, Kr = 0.02, lv.K_REAL
    def pnl(m):
        q = np.sign(df.s) * np.minimum(60, m * df.s.abs() / (2 * Kr))
        return pd.Series((q * df.spread - K * q * q).to_numpy()).groupby(df.day.to_numpy()).sum()
    b = pnl(np.ones(len(df)))
    print("live base k", round(b.sum() / 1e3), "days", len(b))
    for v in VARIANTS:
        dd = pnl(M[v]) - b
        aug = dd[dd.index >= pd.Timestamp("2025-07-31")]
        print(json.dumps({"set": "live", "variant": v, **stats(dd), "from0731_k": round(aug.sum() / 1e3, 1)}), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "hist":
        hist(Path(sys.argv[3]))
    else:
        live()
