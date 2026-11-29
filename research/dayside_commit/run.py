"""dayside_commit: day-level commit rules on our own hourly Ŝ (see README.md, pre-registered).

  .venv/bin/python research/dayside_commit/run.py live    # re-clear live 2025-03..2026-07 -> data/dayside_commit/live.parquet
  .venv/bin/python research/dayside_commit/run.py hist    # fixed-price proxy archive  -> data/dayside_commit/hist.parquet
  .venv/bin/python research/dayside_commit/run.py table
Read-only, no API.
"""
from __future__ import annotations

import json, sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_mayjun"))
import cf  # noqa: E402  (puts sf_shadow, sf60_refit2, kit, shadow_eval on sys.path)
from cf import sh, ld, rs, rd, clear_book, remove  # noqa: E402

OUT = ROOT / "data/dayside_commit"
T = np.arange(6, 24)
SHARE, MABS, A = 2 / 3, 10.0, 0.5
VARS = ("base", "C1", "C2", "C3")
KS = cf.KS


def rule(S: np.ndarray) -> dict:
    """Variants of the 24 gate Ŝ'. Input is ONLY the day's 24 gate Ŝ' values (nothing realised)."""
    S = np.asarray(S, float)
    assert S.shape == (24,)
    s = S[T]
    m = float(np.nanmean(s))
    maj = np.sign(s) == np.sign(m)
    share = float(maj.mean())
    g = share >= SHARE and abs(m) >= MABS
    out = {"base": S.copy()}
    c1, c2, c3 = S.copy(), S.copy(), S.copy()
    if g:
        c1[T[~maj]] = 0.0
        c2[T[~maj]] = m
    c3[T] = A * s + (1 - A) * m
    out.update(C1=c1, C2=c2, C3=c3)
    for v in out:
        out[v][:6] = 0.0  # night off
    return out | {"_m": m, "_share": share, "_g": g, "_minor": T[~maj]}


def live() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
    F25 = cf.feats25()
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index()
    F = F[~F.index.duplicated(keep="last")]
    sp_s = sh.realised_spreads()
    P = sh.Panel(F, sp_s)
    sp = sh.all_spreads()
    _, mk, _ = ld.round_data()
    L26 = json.loads((ROOT / "data/sf_shadow/limits.json").read_text())
    lo26, kn = cf.live_orders26(), cf.krejzac_net()
    rows = []
    for day in P.days:
        ds = str(day.date())
        if not ("2025-03-01" <= ds <= "2026-07-16"):
            continue
        cv = cf.curves(ds)
        hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
        if cv is None or not sp_s.reindex(hrs).notna().all():
            continue
        f = P.F[P.F.index.floor("D") == day]
        if len(f) != 24:
            continue
        gate = sh.gate_of(day)
        sh.masked(sp, day)  # asserts spreads used by the model end before the gate
        assert P.spdf[P.spdf.delivery_utc < gate].delivery_utc.max() < gate
        S = P.S(day).to_numpy()
        if not np.isfinite(S).all():
            continue
        dhat = P.F.d_hat[P.F.index < day].to_dict()
        bias, nb = rd.bias(sh.known_da(day), gate, dhat)
        if nb < rd.MIN_HOURS or not np.isfinite(bias) or abs(bias) > rd.MAX_ABS_BIAS:
            bias = 0.0
        lim = {**cf.DEF26, **{k: v for k, v in L26.get(ds, {}).items() if k in cf.DEF26}} if ds >= "2026" else cf.DEF26
        cap = 60.0
        n, lo, hi = int(lim["max_orders_per_side_per_product"]), float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        R = rule(S)
        bk = {v: {} for v in VARS}
        for v in VARS:
            for h in T:
                s = R[v][h]
                if np.isfinite(s) and s != 0:
                    bk[v][h] = rs.ladder(s, float(f.d_hat.iloc[h] + bias), cap, n, lo, hi)
        if ds >= "2026":
            def live_fn(h, ds=ds):
                lv = lo26.get((ds, h), [])
                return [(sd, p, mw) for sd, p, mw, _ in lv], sum(f_ if sd == "buy" else -f_ for sd, _, _, f_ in lv)
        else:
            def live_fn(h, ds=ds):
                q = kn.get((ds, h), 0.0)
                return ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
        res = cf.reclear(bk, cv, mk, day, live_fn)
        spr = sp_s.reindex(hrs).to_numpy()
        row = {"day": ds, "m": R["_m"], "share": R["_share"], "g": R["_g"], "S": S.tolist(), "spread": spr.tolist()}
        for v in VARS:
            for K in KS:
                row[f"{v}@{K}"] = float(res[v][K].sum())
            row[f"{v}@h"] = res[v][0.0195].tolist()
        rows.append(row)
        print(ds, round(R["_m"], 1), round(R["_share"], 2), R["_g"], {v: round(row[f"{v}@0.0195"]) for v in VARS}, flush=True)
    pd.DataFrame(rows).to_parquet(OUT / "live.parquet")


def hist(K: float = 0.0195) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    H = pd.read_parquet(ROOT / "research/overlay/hist_shat.parquet").set_index("delivery_utc")
    H = H[(H.index >= "2023-07-01")].dropna(subset=["s_hat", "spread"])
    rows = []
    for day, g in H.groupby(H.index.floor("D")):
        if len(g) != 24:
            continue
        S, spr = g.s_hat.to_numpy(), g.spread.to_numpy()
        R = rule(S)
        row = {"day": str(day.date()), "m": R["_m"], "share": R["_share"], "g": R["_g"], "S": S.tolist(), "spread": spr.tolist()}
        for v in VARS:
            q = np.clip(R[v] / (2 * cf.sh.K_REAL), -60, 60)
            ph = q * (spr - K * q)
            row[f"{v}@{K}"] = float(ph.sum())
            row[f"{v}@0.0"] = float((q * spr).sum())
            row[f"{v}@h"] = ph.tolist()
        rows.append(row)
    pd.DataFrame(rows).to_parquet(OUT / "hist.parquet")


def st(x: pd.Series, days: pd.Series) -> dict:
    x = x.reset_index(drop=True); days = days.reset_index(drop=True)
    n = len(x)
    t = lambda y: y.mean() / y.std(ddof=1) * np.sqrt(len(y)) if len(y) > 2 and y.std() > 0 else np.nan
    mo = x.groupby(days.str[:7]).sum()
    h1, h2 = x.iloc[: n // 2], x.iloc[n // 2:]
    return {"n": n, "mean": x.mean(), "t": t(x), "ex5": x.drop(x.nlargest(5).index).mean(), "mo+": int((mo > 0).sum()),
            "mo-": int((mo < 0).sum()), "t_h1": t(h1), "t_h2": t(h2), "nz": int((x != 0).sum())}


def fmt(d):
    return (f"n {d['n']:3d} nz {d['nz']:3d} Δ {d['mean']:+7.0f} €/d t {d['t']:+5.2f} ex5 {d['ex5']:+7.0f} "
            f"mo +{d['mo+']}/-{d['mo-']} halves t {d['t_h1']:+5.2f} / {d['t_h2']:+5.2f}")


def diag(D: pd.DataFrame, K: str, label: str) -> None:
    """Base book: majority vs minority hour PnL, split by realised one-sided vs mixed."""
    Hp = np.vstack(D["base@h"].to_numpy()); S = np.vstack(D.S.to_numpy()); sp = np.vstack(D.spread.to_numpy())
    m = S[:, T].mean(1, keepdims=True)
    minor = np.zeros_like(S, bool); minor[:, T] = np.sign(S[:, T]) != np.sign(m)
    major = np.zeros_like(S, bool); major[:, T] = ~minor[:, T]
    msp = sp[:, T].mean(1, keepdims=True)
    one = (np.sign(sp[:, T]) == np.sign(msp)).mean(1) >= 0.75
    ourmixed = (D.share.to_numpy() < SHARE)
    minor_pnl = (Hp * minor).sum(1); major_pnl = (Hp * major).sum(1)
    agree = np.sign(m[:, 0]) == np.sign(msp[:, 0])
    print(f"[{label}] days {len(D)}; realised one-sided {one.mean():.2f}; our share<2/3 (mixed Ŝ) {ourmixed.mean():.2f}; "
          f"G days {D.g.mean():.2f}; minority hours/day {minor.sum(1).mean():.1f}; "
          f"|Ŝ|>=2.34 on T {(np.abs(S[:, T]) >= 2.34).mean():.2f}")
    for nm, sel in (("one-sided", one), ("mixed", ~one), ("one-sided & our mean right", one & agree),
                    ("one-sided & our mean wrong", one & ~agree), ("G days", D.g.to_numpy()), ("G & one-sided", D.g.to_numpy() & one)):
        if sel.sum() == 0:
            continue
        print(f"   {nm:28s} n {sel.sum():3d}  base {(minor_pnl + major_pnl)[sel].mean():+7.0f}/d  majority {major_pnl[sel].mean():+7.0f}/d"
              f"  minority {minor_pnl[sel].mean():+7.0f}/d  minority hit {((np.sign(S) == np.sign(sp))[minor & sel[:, None]]).mean():.3f}"
              f"  majority hit {((np.sign(S) == np.sign(sp))[major & sel[:, None]]).mean():.3f}")


def table() -> None:
    for label, p, Ks in (("LIVE re-clear 60 MW", OUT / "live.parquet", [str(k) for k in KS]),
                         ("HIST proxy 60 MW", OUT / "hist.parquet", ["0.0195", "0.0"])):
        if not p.exists():
            continue
        D = pd.read_parquet(p).sort_values("day").reset_index(drop=True)
        print(f"\n== {label}  {D.day.min()}..{D.day.max()}  base/d {D['base@' + Ks[0]].mean():+.0f}")
        diag(D, Ks[0], label)
        for v in VARS[1:]:
            for K in Ks:
                print(f"  {v} K{K:6s} " + fmt(st(D[f"{v}@{K}"] - D[f"base@{K}"], D.day)))
            x = D[f"{v}@{Ks[0]}"] - D[f"base@{Ks[0]}"]
            print("     months: " + " ".join(f"{k[2:]}:{v_/1e3:+.0f}" for k, v_ in x.groupby(D.day.str[:7]).sum().items()))
            if label.startswith("LIVE"):
                for nm, sel in (("2025", D.day < "2026"), ("2026", D.day >= "2026")):
                    print(f"     {nm}: " + fmt(st(x[sel], D.day[sel])))


if __name__ == "__main__":
    {"live": live, "hist": hist, "table": table}[sys.argv[1]]()
