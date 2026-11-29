"""Candidate size multipliers / placement rules vs the live book, paired daily Δ.

Panel /tmp/sfcs/panel.parquet from table.py. Ŝ' = Ŝ_v2r + drift (+ thermal live). Candidates (m ∈ [0,1] on q):
  C1 sdis50  m = 0.5 when sign(sstr) ≠ sign(Ŝ')   (structural part of Ŝ_v2 disagrees with the book side)
  C2 sdis0   m = 0    "        "
  C3 sdis25  m = 0.25 "        "
  C4 frac    m = clip(0.25 + 1.5·frac_str, 0.25, 1)   frac_str = sstr·sgn/|Ŝ'| (graded agreement)
  C5 olsq    OLS edge ê = E[sgn·spread | feats], fit on hist+L12 only; m = clip(ê/(0.04·q0), 0, 1)
  P1 agg     placement only (q unchanged): agreeing hours with |Ŝ'| ≥ 13 put the FULL q on the +20 ladder (FRAC 1)
  P2 pass    placement only: disagreeing hours drop the aggressive half (v2rb ladder, full q)
  P1' aggall as P1 without the agreement condition (every |Ŝ'| ≥ 13 hour full q at +20)
  P1'' agg20  as P1' with threshold |Ŝ'| ≥ 20 (added after the live re-clear, live_p1.py; not tier-eligible)
  C6 adapt<k> m = 0.5 on disagreeing hours only while their trailing k-day settled edge < 1.8 EUR/MWh (break-even)
  C1+P1      both
Live proxy (sf60_refit/vs_live.py): pnl = q·spread − 0.02q² (placement rules are invisible to it).
History: 550 d gate engine (DA-curve re-clear + realised self-impact k 0.0195, live ladder strategy_v2rs.ladder =
v2rs+H13, limits off rec d_hat+shift), as research/sf_r3/arch_eval.py; base reproduces its 'on' arm (8259.2k).
Actual fills: runs/live/pnl.jsonl per-hour fills of v2rs days; scaled pnl ≈ m·pnl (linear, ignores impact relief).
"""
import json, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "research/sizing", ROOT / "research/crowd180"):
    sys.path.insert(0, str(p))
from bot import backtest as bk, strategy_v2rs as rs, strategy_v2 as v2
from bot._v1_backtest import load_curves
from bot._v2_backtest import clear_book

P = pd.read_parquet("/tmp/sfcs/panel.parquet")
sg = np.sign(P.S)
dis = P.ag_sstr == 0
TR = (P.win == "hist") | P.win.str.match("L[12]")
# C5 OLS on train windows only
Xc = pd.DataFrame({"one": 1.0, "ag_sstr": P.ag_sstr, "frac": P.frac_str.clip(-2, 3), "absS": P.absS.clip(upper=60),
                   "disp": P.disp, "tight": P.tight, "wkend": P.wkend.astype(float), "coh": P.coh,
                   **{f"b{b}": (P.block == b).astype(float) for b in ("00-05", "06-09", "10-15", "16-19")}})
beta, *_ = np.linalg.lstsq(Xc[TR].to_numpy(), P.edge[TR].to_numpy(), rcond=None)
ehat = Xc.to_numpy() @ beta
q0 = np.minimum(60, P.absS / 0.039)
M = {"C1 sdis50": np.where(dis, 0.5, 1.0), "C2 sdis0": np.where(dis, 0.0, 1.0), "C3 sdis25": np.where(dis, 0.25, 1.0),
     "C4 frac": np.clip(0.25 + 1.5 * P.frac_str, 0.25, 1.0).to_numpy(),
     "C5 olsq": np.clip(ehat / (0.04 * q0.clip(lower=1)), 0, 1)}
# C6 adaptive (gate-legal): m = 0.5 on disagreeing hours only while the trailing mean edge sgn(Ŝ')·spread of
# disagreeing hours over settled days D−2−k..D−2 is below the m=0.5 break-even 0.02·60·1.5 = 1.8 EUR/MWh (not fitted)
de = P[dis].groupby("day").edge.agg(["sum", "count"])
for k in (28, 42, 56):
    tr = {}
    for d in P.day.unique():
        w = de[(de.index <= d - pd.Timedelta(days=2)) & (de.index > d - pd.Timedelta(days=2 + k))]
        tr[d] = w["sum"].sum() / w["count"].sum() if w["count"].sum() >= 30 else np.nan
    te = P.day.map(tr).to_numpy()
    M[f"C6 adapt{k}"] = np.where(dis & (te < 1.8), 0.5, 1.0)
PLACE = {"P1 agg": "agg", "P1' aggall": "aggall", "P1'' agg20": "agg20", "P2 pass": "pass", "C1+P1": "agg"}


def st(d):
    d = d.dropna(); n = len(d)
    t = d.mean() / (d.std() / np.sqrt(n)) if n > 2 and d.std() > 0 else np.nan
    return {"n": n, "Δk": round(d.sum() / 1e3, 1), "€/d": round(d.mean()), "t": round(t, 2), "ex5k": round(d.sort_values().iloc[:-5].sum() / 1e3, 1)}


def proxy(m):
    q = sg * np.minimum(60, m * P.absS / 0.039)
    return pd.Series((q * P.spread - 0.02 * q * q).to_numpy(), index=P.index).groupby(P.day).sum()


# ---------- history engine ----------
H = P[P.win == "hist"]
rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))]).drop_duplicates("delivery_utc").set_index("delivery_utc")
_G = {}


def _init():
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(archive).set_index("delivery_utc")
    ix = H.index.intersection(rec.index)
    cv = load_curves(archive)
    _G.update(px=px, ix=ix, cv={t: cv[t] for t in ix if t in cv}, DL=(rec.d_hat + rec["shift"]).reindex(ix))


def book(s, d, m, mode, agree):
    cap = min(60.0, m * abs(s) / (2 * v2.K_REAL))
    if cap <= 0:
        return []
    if mode == "agg20" and abs(s) >= 20 or (mode == "agg" and agree or mode == "aggall") and abs(s) >= rs.WEAK_S:
        return rs._tranches(s, d, cap, 10, -500.0, 4000.0, rs.OFF)
    if mode == "pass" and not agree:
        return v2.ladder(s, d, cap, 10, -500.0, 4000.0)
    return rs.ladder(s, d, cap, 10, -500.0, 4000.0)


def run(name):
    px, ix, cv, DL = _G["px"], _G["ix"], _G["cv"], _G["DL"]
    key = "C1 sdis50" if name == "C1+P1" else name
    hm = pd.Series(M[key] if key in M else np.ones(len(P)), index=P.index)
    mode = PLACE.get(name, "")
    out = {}
    for t in ix:
        c = cv.get(t)
        if c is None or not np.isfinite(px.at[t, "realised"]):
            continue
        ob = book(float(H.S[t]), float(DL[t]), float(hm[t]), mode, bool(H.ag_sstr[t]))
        if not ob:
            out[t] = 0.0; continue
        base, p, fills = clear_book(*c, ob)
        net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out[t] = net * (px.at[t, "realised"] - 0.0195 * net - (px.at[t, "da"] + (p - base)))
    s = pd.Series(out)
    return name, s.groupby(s.index.floor("D")).sum()


def actual():
    L = [json.loads(l) for l in open(ROOT / "runs/live/pnl.jsonl")]
    rows = []
    for r in L:
        if not r["strategy"].startswith("v2rs") or r.get("voided_by"):
            continue
        for h in r["hours"]:
            rows.append({"t": pd.Timestamp(r["day"], tz="UTC") + pd.Timedelta(hours=int(h["hour"])), "pnl": h["pnl"], "filled": h["filled"], "mw": h["mw"]})
    A = pd.DataFrame(rows).groupby("t").agg(pnl=("pnl", "sum"), filled=("filled", "sum"), mw=("mw", "sum"))
    return A


if __name__ == "__main__":
    print("C5 OLS β (train hist+L12):", dict(zip(Xc.columns, np.round(beta, 2))))
    print("mean m by window:", {k: P.assign(m=v).groupby("win").m.mean().round(3).to_dict() for k, v in M.items()})
    print("share disagree hours by window:", P.groupby("win").ag_sstr.apply(lambda x: round(1 - x.mean(), 3)).to_dict())
    base = proxy(np.ones(len(P)))
    R = {}
    names = list(M)
    for k in names:
        R[k] = proxy(M[k]) - base
    with Pool(8, initializer=_init) as pool:
        E = dict(pool.map(run, ["base"] + names + list(PLACE)))
    print("hist engine base k", round(E["base"].sum() / 1e3, 1), "(sf_r3 'on' = 8259.2)")
    W = ["L1 25-01..03", "L2 25-04..07-30", "L3 25-07-31..10-31", "L4 25-11-01.."]
    dwin = P.groupby("day").win.first()
    rows = []
    for k in names + list(PLACE):
        dh = E[k] - E["base"]; sh = st(dh)
        r = {"cand": k, "hist Δk": sh["Δk"], "hist t": sh["t"], "hist ex5": sh["ex5k"]}
        if k in R:
            d = R[k]
            for w in W:
                x = st(d[dwin.reindex(d.index) == w]); r[f"{w[:2]} €/d"] = x["€/d"]; r[f"{w[:2]} t"] = x["t"]
            lv = st(d[dwin.reindex(d.index) != "hist"]); tr = st(d[dwin.reindex(d.index).isin(W[:2])]); oo = st(d[dwin.reindex(d.index).isin(W[2:])])
            hp = st(d[dwin.reindex(d.index) == "hist"])
            r.update({"histproxy t": hp["t"], "live Δk": lv["Δk"], "live t": lv["t"], "live ex5": lv["ex5k"], "L12 t": tr["t"], "L34(OOS) Δk": oo["Δk"], "L34 t": oo["t"]})
            z = (sh["t"] + lv["t"]) / np.sqrt(2)
            worst = min(r[f"{w[:2]} €/d"] for w in W)
            r["z"] = round(z, 2)
            r["TierA"] = sh["t"] >= 2 and lv["Δk"] >= 0 and sh["ex5k"] > 0
            r["TierB"] = bool(np.sign(sh["t"]) == np.sign(lv["t"]) and z >= 2 and worst > -2000)
        rows.append(r)
    T = pd.DataFrame(rows)
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
    print("\nΔ = candidate − live book. hist = 550 d engine; L1..L4 = live proxy windows; live = L1..L4 pooled.")
    print(T.to_string(index=False))
    # actual fills
    A = actual().join(P[["ag_sstr", "absS", "win"]], how="inner")
    A["m"] = pd.Series(M["C1 sdis50"], index=P.index).reindex(A.index)
    print(f"\nActual fills (runs/live/pnl.jsonl v2rs, {A.index.floor('D').nunique()} d, {A.index.min().date()}..{A.index.max().date()}):")
    print(A.groupby(["win", "ag_sstr"]).agg(hours=("pnl", "size"), pnl_h=("pnl", "mean"), filled=("filled", "mean")).round(1).to_string())
    for k in names:
        mm = pd.Series(M[k], index=P.index).reindex(A.index)
        d = ((mm - 1) * A.pnl).groupby(A.index.floor("D")).sum()
        print(f"  {k:10s} actual-fill Δ (m·pnl): {st(d)}  OOS 07-31+: {st(d[d.index >= pd.Timestamp('2025-07-31', tz='UTC')])}")
    T.to_csv(Path(__file__).with_name("results.csv"), index=False)
