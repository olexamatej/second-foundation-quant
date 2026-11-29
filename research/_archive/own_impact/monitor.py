"""Our live DA price impact and fill rate, from released live curves + our settled orders (read-only).

  uv run python -I research/own_impact/fetch.py        # GET-only refresh (curves, scp pnl.jsonl)
  uv run python -I research/own_impact/monitor.py      # report + CSVs in research/own_impact/cache/out/
  uv run python -I research/own_impact/monitor.py --self-check

Per settled (day, hour) with our orders:
  * DA with us = clear(live curve)  (must equal the published DA logged in pnl.jsonl -> self-check);
  * DA without us = clear(live curve minus all our orders: buy L adds MW to demand at p <= L, sell at p >= L);
  * own_move = adverse move sgn(net)·(DA_with − DA_ex), per filled MW = own k;
  * model: k_hist·|net| (bot.impact K_EUR_PER_MWH_PER_MW) and impact_mw(hour, side, |net|) (PROFILE, taker);
  * fill rate by side and by limit distance from DA_ex (aggressiveness, EUR/MWh);
  * x3 / x9 counterfactual: same ladder with every order's MW scaled to the 180 MW phase, re-cleared on the
    curve without us: move, filled MW, PnL at the logged realised (realised impact NOT included, see report).
Phase from the round's submit time: < 23:00 UTC 20 MW, < 03:00 UTC 60 MW, else 180 MW.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from bot.impact import K_EUR_PER_MWH_PER_MW as K_HIST  # noqa: E402
from bot.impact import clear, clear_with_order, impact_mw  # noqa: E402

CACHE = HERE / "cache"
SHARED = ROOT / "research/scripts/live_impact/cache"
OUT = CACHE / "out"
EPS = 1e-9


# ---------------------------------------------------------------- pure functions
def phase_of(submitted_utc: str) -> int:
    t = pd.Timestamp(submitted_utc)
    if t < pd.Timestamp("2026-11-28T23:00:00Z"):
        return 20
    return 60 if t < pd.Timestamp("2026-11-29T03:00:00Z") else 180


def add_orders(p, S, D, orders, f=1.0):
    """Curves with our orders (side, limit, mw) added f times (f = −1 removes them)."""
    S, D = S.copy(), D.copy()
    for side, L, mw in orders:
        if side == "buy":
            D = D + f * mw * (p <= L + EPS)
        else:
            S = S + f * mw * (p >= L - EPS)
    return S, D


def fills(p, S, D, orders):
    """(DA, per-order filled MW) for curves that already contain `orders`; marginal steps share pro rata."""
    P, Q = clear(p, S, D)
    k = int(np.searchsorted(p, P - EPS))
    out = []
    for side, L, mw in orders:
        if side == "buy":
            if L > P + EPS:
                out.append(mw)
            elif L < P - EPS:
                out.append(0.0)
            else:
                above = D[k + 1] if k + 1 < len(p) else 0.0
                at = D[k] - above
                out.append(mw * float(np.clip((Q - above) / at, 0, 1)) if at > EPS else 0.0)
        else:
            if L < P - EPS:
                out.append(mw)
            elif L > P + EPS:
                out.append(0.0)
            else:
                below = S[k - 1] if k > 0 else 0.0
                at = S[k] - below
                out.append(mw * float(np.clip((Q - below) / at, 0, 1)) if at > EPS else 0.0)
    return P, np.array(out)


def hour_row(p, S, D, orders, filled_log, da_log, realised, scale):
    """One hour: reconstruction, impact without us, scaled counterfactual."""
    da, fl = fills(p, S, D, orders)
    S0, D0 = add_orders(p, S, D, orders, -1.0)
    da0 = clear(p, S0, D0)[0]
    sg = np.array([1.0 if o[0] == "buy" else -1.0 for o in orders])
    net = float((sg * np.asarray(filled_log)).sum())
    gross = float(np.sum([o[2] for o in orders]))
    s_net = np.sign(net) if net else (sg[0] if len(sg) else 0.0)
    r = dict(da_log=da_log, da_rec=da, da_ex=da0, net=net, gross_mw=gross,
             filled=float(np.sum(filled_log)), fill_rec_err=float(np.max(np.abs(fl - filled_log))) if len(fl) else 0.0,
             own_move=s_net * (da - da0), side="buy" if s_net > 0 else "sell")
    r["model_k"] = K_HIST * abs(net)
    # scaled counterfactual on the curve without us
    so = [(s, L, mw * scale) for s, L, mw in orders]
    S1, D1 = add_orders(p, S0, D0, so, 1.0)
    da1, f1 = fills(p, S1, D1, so)
    net1 = float((sg * f1).sum())
    r |= dict(cf_da=da1, cf_move=s_net * (da1 - da0), cf_net=net1, cf_gross=gross * scale,
              pnl_log=float(net * (realised - da)) if np.isfinite(realised) else np.nan,
              cf_pnl=float(net1 * (realised - da1)) if np.isfinite(realised) else np.nan,
              cf_pnl_noimp=float(net1 * (realised - da0)) if np.isfinite(realised) else np.nan)
    # pure taker slope at 180 MW on the curve without us (the 'k' of the live book)
    r["taker180_buy"] = (clear(p, S0, D0 + 180)[0] - da0) / 180
    r["taker180_sell"] = (da0 - clear(p, S0 + 180, D0)[0]) / 180
    r["taker60"] = ((clear(p, S0, D0 + 60)[0] - da0) + (da0 - clear(p, S0 + 60, D0)[0])) / 120
    # aggressiveness of each order vs DA without us
    r["_ord"] = [(s, (L - da0) if s == "buy" else (da0 - L), mw, f) for (s, L, mw), f in zip(orders, filled_log)]
    return r


def boot(df: pd.DataFrame, num: str, den: str | None = None, n=2000, seed=0) -> tuple[float, float, float]:
    """Mean (or ratio of sums) with 90 % bootstrap over days."""
    g = df.groupby("day")
    a = g[num].sum().to_numpy()
    b = g[den].sum().to_numpy() if den else g[num].count().to_numpy().astype(float)
    if len(a) == 0 or b.sum() == 0:
        return np.nan, np.nan, np.nan
    idx = np.random.default_rng(seed).integers(0, len(a), (n, len(a)))
    m = a[idx].sum(1) / np.maximum(b[idx].sum(1), EPS)
    return float(a.sum() / b.sum()), float(np.percentile(m, 5)), float(np.percentile(m, 95))


# ---------------------------------------------------------------- I/O
def load_curves() -> dict[str, dict]:
    out = {}
    for c in (SHARED, CACHE):
        for f in sorted(c.glob("curves_*.json")):
            try:
                j = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            for x in j.get("products", []):
                out[str(pd.Timestamp(x["delivery_start"]).tz_convert("UTC"))] = x
    return out


def load_rounds() -> list[dict]:
    rows = {}
    api = CACHE / "pnl_api.jsonl"  # team results via API when the VM log is unreachable (VM log wins)
    lines = (api.read_text().splitlines() if api.exists() else []) + (CACHE / "pnl.jsonl").read_text().splitlines()
    for line in lines:
        r = json.loads(line)
        if r.get("voided_by"):
            continue
        rows[r["day"]] = r  # last settled round per delivery day
    return list(rows.values())


def build() -> pd.DataFrame:
    curves = load_curves()
    rows = []
    R = load_rounds()
    first60 = min([r["day"] for r in R if r.get("submitted_utc") and phase_of(r["submitted_utc"]) >= 60] or ["9999"])
    for r in R:
        if r.get("submitted_utc"):
            ph = phase_of(r["submitted_utc"])
        else:  # API rows: phase from the largest per-hour book
            g = max(sum(o["mw"] for o in r["hours"] if o["hour"] == h) for h in {o["hour"] for o in r["hours"]})
            ph = 180 if g > 60.001 else 60 if (g > 20.001 or r["day"] >= first60) else 20
        by_h: dict[str, list] = {}
        for o in r["hours"]:
            by_h.setdefault(o["hour"], []).append(o)
        for h, os_ in by_h.items():
            t = str(pd.Timestamp(f"{r['day']} {h}:00", tz="UTC"))
            x = curves.get(t)
            if x is None or any(o.get("filled") is None or o.get("da") is None for o in os_):
                continue
            p, S, D = (np.asarray(x[k], float) for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
            orders = [(o["side"], float(o["price"]), float(o["mw"])) for o in os_]
            rl = os_[0].get("realised")
            row = hour_row(p, S, D, orders, [float(o["filled"]) for o in os_], float(os_[0]["da"]),
                           float(rl) if rl is not None else np.nan, 180.0 / ph)
            row["model_prof"] = impact_mw(int(h), row["side"], abs(row["net"]))
            rows.append(dict(day=r["day"], hour=int(h), phase=ph, n_orders=len(orders)) | row)
    return pd.DataFrame(rows)


def report(H: pd.DataFrame) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    H.drop(columns="_ord").to_csv(OUT / "hours.csv", index=False)
    print(f"hours {len(H)}, days {H.day.nunique()} ({H.day.min()}..{H.day.max()}); "
          f"phases {H.groupby('phase').day.nunique().to_dict()}")
    print(f"recon: max|DA_rec−DA_pub| {np.abs(H.da_rec - H.da_log).max():.2e}, max fill err {H.fill_rec_err.max():.2e} MW")
    for ph, g in H.groupby("phase"):
        f = g[g.net.abs() > EPS].assign(absnet=lambda x: x.net.abs())
        print(f"\n=== phase {ph} MW: {g.day.nunique()} d, {len(g)} h, traded h {len(f)}, mean |net| {f.absnet.mean():.1f} MW, "
              f"gross {g.gross_mw.mean():.1f} MW")
        m, lo, hi = boot(f, "own_move")
        print(f"own DA move (adverse, EUR/MWh): mean {m:+.3f} [{lo:+.3f}, {hi:+.3f}]  P(move>0) {(f.own_move > 1e-6).mean():.2f}")
        k, klo, khi = boot(f, "own_move", "absnet")
        print(f"own k = Σmove/Σ|net|: {k:.4f} [{klo:.4f}, {khi:.4f}]  vs hist k {K_HIST}  "
              f"model k·|net| mean {f.model_k.mean():.3f}, PROFILE taker mean {f.model_prof.mean():.3f}; "
              f"actual/PROFILE {f.own_move.sum() / f.model_prof.sum():.2f}")
        for sd in ("buy", "sell"):
            o = [x for L in g._ord for x in L if x[0] == sd]
            if o:
                mw = sum(x[2] for x in o); fl = sum(x[3] for x in o)
                print(f"  fill {sd}: {fl / mw:.2f} of {mw:.0f} MW ({len(o)} orders)")
        O = pd.DataFrame([x for L in g._ord for x in L], columns=["side", "aggr", "mw", "filled"])
        O["bin"] = pd.cut(O.aggr, [-np.inf, -20, -10, -5, 0, 5, 10, 20, 40, np.inf])
        t = O.groupby("bin", observed=True).agg(mw=("mw", "sum"), filled=("filled", "sum"), n=("mw", "size"))
        t["fill"] = t.filled / t.mw
        print("  fill by limit − DA_ex (EUR/MWh, + = aggressive):\n" + t.round(2).to_string().replace("\n", "\n    "))
        tk = (g.taker180_buy + g.taker180_sell) / 2
        gg = g.assign(tk=tk)
        m, lo, hi = boot(gg, "tk")
        m6, lo6, hi6 = boot(gg, "taker60")
        print(f"live taker slope (curve w/o us): 60 MW {m6:.4f} [{lo6:.4f}, {hi6:.4f}], 180 MW {m:.4f} [{lo:.4f}, {hi:.4f}] EUR/MWh/MW")
        sc = 180 // ph
        cm, clo, chi = boot(f, "cf_move")
        dmean = f.groupby("day").cf_move.mean()
        ck, cklo, ckhi = boot(f.assign(an=f.cf_net.abs()), "cf_move", "an")
        print(f"x{sc} counterfactual (same ladder → 180 MW): move {cm:.2f} [{clo:.2f}, {chi:.2f}] EUR/MWh, "
              f"k_eff {ck:.4f} [{cklo:.4f}, {ckhi:.4f}], mean |net| {f.cf_net.abs().mean():.0f} MW, "
              f"hours move>5 {(f.cf_move > 5).mean():.1%}, days mean>5 {(dmean > 5).mean():.1%} ({len(dmean)} d)")
        e = f.dropna(subset=["cf_pnl"])
        print(f"  PnL/day: logged {e.groupby('day').pnl_log.sum().mean():,.0f}, x{sc} {e.groupby('day').cf_pnl.sum().mean():,.0f} "
              f"(DA impact cost {(e.cf_pnl_noimp - e.cf_pnl).groupby(e.day).sum().mean():,.0f}/day; realised impact not modelled)")


def self_check() -> bool:
    ok = True
    H = build()
    err = np.abs(H.da_rec - H.da_log)
    exact = float((err < 1e-4).mean())  # curve prices are published at 4 decimals
    e2 = float(H.fill_rec_err.max())
    c1, c2 = exact >= 0.999, e2 < 1e-3
    print(f"[{'PASS' if c1 else 'FAIL'}] reconstructed DA with our orders == published DA (|err|<1e-4): "
          f"{exact:.4%} of {len(H)} h, max err {err.max():.2e}")
    for r in H[err >= 1e-4].itertuples():
        print(f"    outlier {r.day} h{r.hour:02d}: published {r.da_log:.4f} reconstructed {r.da_rec:.4f}")
    print(f"[{'PASS' if c2 else 'FAIL'}] reconstructed per-order fills == logged fills: max err {e2:.2e} MW")
    # synthetic known truth: add an order with bot.impact.clear_with_order to a live curve, remove it with ours
    curves = load_curves()
    rng = np.random.default_rng(1)
    bad = 0
    keys = list(curves)
    for t in rng.choice(keys, 200):
        x = curves[t]
        p, S, D = (np.asarray(x[k], float) for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
        base = clear(p, S, D)[0]
        side = "buy" if rng.random() < .5 else "sell"
        L = float(p[rng.integers(0, len(p))])
        mw = float(rng.uniform(1, 180))
        P_ref, f_ref = clear_with_order(p, S, D, side, mw, L)
        S1, D1 = add_orders(p, S, D, [(side, L, mw)])
        P1, f1 = fills(p, S1, D1, [(side, L, mw)])
        S0, D0 = add_orders(p, S1, D1, [(side, L, mw)], -1.0)
        bad += not (abs(P1 - P_ref) < 1e-9 and abs(f1[0] - f_ref) < 1e-6 and abs(clear(p, S0, D0)[0] - base) < 1e-9)
    c3 = bad == 0
    print(f"[{'PASS' if c3 else 'FAIL'}] synthetic add/remove vs bot.impact.clear_with_order: {bad}/200 mismatches")
    ok = c1 and c2 and c3
    print("SELF-CHECK", "PASS" if ok else "FAIL")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    if a.self_check:
        sys.exit(0 if self_check() else 1)
    report(build())


if __name__ == "__main__":
    main()
