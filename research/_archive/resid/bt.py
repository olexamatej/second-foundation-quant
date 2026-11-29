"""Candidate "resid": add w · mean(daily residual) over the last N settled days (≤ D−lag) to Ŝ, clip ±CAP.

One constant per day. Two forms:
  B (stacked)   Ŝ = Ŝ_live + clip(w · mean_N(s − Ŝ_live)),  Ŝ_live = Ŝ_v2r + v2rb drift (k 0.5, hl 10, ≤ D−2, cap 15)
  A (replace)   Ŝ = Ŝ_v2r  + clip(w · mean_N(s − Ŝ_v2r)),   v2rb drift removed (= the /tmp/sfq/wf.py formula)

Archive gate: 550 days of research/sizing rec parquet (Ŝ_v2r, D̂, v2rd bias), v2rs book (agg20_0.5), settlement
as research/sizing/evaluate.py (zero-team DA curves re-cleared, realised − K·net). 20 MW/1 order, 60 and 180 MW/10.
Live replay: hours.parquet from research/sizing/overlay_tilt.py (live Ŝ inverted from the live limits, clean =
Ŝ_v2r + drift), settled with overlay_tilt.settle; residual = (realised − DA) − clean, as the bot can compute it.

  uv run python -I research/resid/bt.py archive --out /tmp/resid/arch
  uv run python -I research/resid/bt.py live --hours /tmp/resid/ot_vm/hours.parquet /tmp/resid/ot_loc/hours.parquet
  uv run python -I research/resid/bt.py --self-check [--hours ... --daily ...]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/sizing"))

from bot import _v2rb_core as cb  # noqa: E402

# ---------- candidate (pure; KILL, so not in bot/) ----------
MIN_HOURS = 20
LOOKBACK = 14  # days


def daily_residuals(delivery_utc, spread, s_hat) -> pd.Series:
    """Mean(spread − Ŝ) per UTC day with ≥ MIN_HOURS hours where both are finite; index = day (UTC midnight)."""
    t = pd.DatetimeIndex(pd.to_datetime(pd.Series(delivery_utc), utc=True))
    r = pd.Series(np.asarray(spread, float) - np.asarray(s_hat, float), index=t)
    r = r[np.isfinite(r.to_numpy())]
    r = r[~r.index.duplicated(keep="last")]
    g = r.groupby(r.index.floor("D")).agg(["mean", "count"])
    return g.loc[g["count"] >= MIN_HOURS, "mean"].sort_index()


def correction(daily: pd.Series, day: pd.Timestamp, n: int, lag: int, w: float, cap: float) -> float:
    if n <= 0 or w == 0 or len(daily) == 0:
        return 0.0
    last = day - pd.Timedelta(days=lag)
    r = daily[(daily.index <= last) & (daily.index > last - pd.Timedelta(days=LOOKBACK))]
    if len(r) < n:
        return 0.0
    return float(np.clip(w * r.iloc[-n:].mean(), -cap, cap))


DRIFT = dict(k=0.5, half_life=10.0, min_days=5, cap=15.0)  # = bot/strategy_v2rb.py
LAGS = (3, 4)
WS = (0.5, 1.0)
N = 5
CAP = 15.0


def variant_names() -> list[str]:
    return ["v2r", "live"] + [f"{f}{w:g}_L{lag}" for f in "BA" for w in WS for lag in LAGS]


def shifts(hourly: pd.DataFrame, drift: pd.Series) -> pd.DataFrame:
    """Per-day Ŝ shift (added to Ŝ_v2r) for every variant. hourly: delivery_utc, spread, s_v2r; drift per day."""
    days = sorted(drift.index)
    r2r = daily_residuals(hourly["delivery_utc"], hourly["spread"], hourly["s_v2r"])
    rB = (r2r - drift.reindex(r2r.index)).dropna()
    out = {}
    for d in days:
        row = {"v2r": 0.0, "live": drift[d]}
        for w in WS:
            for lag in LAGS:
                row[f"B{w:g}_L{lag}"] = drift[d] + correction(rB, d, N, lag, w, CAP)
                row[f"A{w:g}_L{lag}"] = correction(r2r, d, N, lag, w, CAP)
        out[d] = row
    return pd.DataFrame.from_dict(out, orient="index")


def archive_inputs():
    from bot import backtest as bk
    from bot._v1_backtest import load_curves
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))],
                    ignore_index=True).drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    return rec, prices, archive, load_curves


def archive_hourly(rec, prices) -> pd.DataFrame:
    px = prices.set_index("delivery_utc")["spread"]
    h = pd.DataFrame({"delivery_utc": rec["delivery_utc"], "s_v2r": rec["s_hat"].to_numpy(float)})
    h["spread"] = px.reindex(h["delivery_utc"]).to_numpy(float)
    return h


def archive_drift(prices, rec) -> pd.Series:
    """v2rb drift per rec day, as the bot computes it (cb.shift on gate-masked spreads, Ŝ_v2r store = rec)."""
    sp = prices[["delivery_utc", "spread"]].dropna()
    shat = pd.Series(rec["s_hat"].to_numpy(float), index=pd.DatetimeIndex(rec["delivery_utc"]))
    out = {}
    for d in sorted(rec["day"].unique()):
        D = pd.Timestamp(d, tz="UTC")
        out[D] = cb.shift(sp, shat, D, DRIFT["k"], DRIFT["half_life"], DRIFT["min_days"], DRIFT["cap"]) or 0.0
    return pd.Series(out)


# ---------- archive settlement (research/sizing/evaluate.py engine) ----------
_G: dict = {}


def _init(rec, px, curves, kreal, sh):
    _G.update(rec=rec, px=px, curves=curves, kreal=kreal, sh=sh)


def v2rs_book(s, d, cap, n, lo=-500.0, hi=4000.0):
    from evaluate import K0, tranches
    q = min(cap, abs(s) / (2 * K0))
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or q <= 0:
        return []
    if n < 2:
        return tranches(s, d, q, n, lo, hi)
    na = max(1, round(n * 0.5))
    return tranches(s, d, q * 0.5, na, lo, hi, off=20.0) + tranches(s, d, q * 0.5, n - na, lo, hi)


def settle(job):
    from bot._v2_backtest import clear_book
    name, limit, n = job
    rec, px, curves, sh = _G["rec"], _G["px"], _G["curves"], _G["sh"]
    out = []
    for day, g in rec.groupby("day", sort=True):
        add = float(sh.loc[pd.Timestamp(day, tz="UTC"), name])
        pnl = mwh = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            ob = v2rs_book(r.s_hat + add, r.d_hat + r.shift, limit, n)
            if not ob:
                continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
            pnl += net * (pr["realised"] - _G["kreal"] * net - (pr["da"] + p - base))
            mwh += abs(net)
        out.append({"day": day, "pnl": pnl, "mwh": mwh, "shift": add})
    return name, limit, pd.DataFrame(out)


def paired(x: pd.Series) -> dict:
    x = x.dropna()
    t = float(x.mean() / x.std() * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0
    return {"d": round(float(x.mean())), "t": round(t, 2), "pos": f"{int((x > 0).sum())}/{int((x != 0).sum())}",
            "drop_top5": round(float(x.sort_values(ascending=False).iloc[5:].mean())),
            "last90": round(float(x.tail(90).mean()))}


def run_archive(out: Path, procs: int) -> None:
    from bot.impact import REALISED_K_IMBALANCE
    rec, prices, archive, load_curves = archive_inputs()
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    t0 = time.time()
    drift = archive_drift(prices, rec)
    sh = shifts(archive_hourly(rec, prices), drift)
    print(f"shifts {time.time() - t0:.0f}s; mean|shift| by variant:", sh.abs().mean().round(2).to_dict(), flush=True)
    out.mkdir(parents=True, exist_ok=True)
    sh.to_csv(out / "shifts.csv")
    jobs = [(v, L, 1 if L == 20 else 10) for L in (20.0, 60.0, 180.0) for v in variant_names()]
    res = {}
    with Pool(procs, initializer=_init, initargs=(rec, prices.set_index("delivery_utc"), curves,
                                                  REALISED_K_IMBALANCE, sh)) as pool:
        for name, L, d in pool.imap_unordered(settle, jobs):
            d.to_csv(out / f"{name}_{L:g}.csv", index=False)
            res[(name, L)] = d.set_index("day")["pnl"]
            print(f"{name} {L:g} {d.pnl.mean():.0f}/d  {time.time() - t0:.0f}s", flush=True)
    report(res, "archive 550 d")


def report(res: dict, title: str) -> None:
    for L in sorted({k[1] for k in res}):
        base = res[("live", L)]
        print(f"\n== {title}, {L:g} MW: live {base.mean():,.0f} €/d; Δ vs live (and vs v2r)")
        for v in variant_names():
            if ("v2r", L) not in res or (v, L) not in res or v == "live":
                continue
            print(f"{v:>10s} vs live {json.dumps(paired(res[(v, L)] - base))}"
                  f"   vs v2r {json.dumps(paired(res[(v, L)] - res[('v2r', L)]))}")


# ---------- live replay ----------
def live_frames(paths: list[str]) -> pd.DataFrame:
    H = pd.concat([pd.read_parquet(p) for p in paths], ignore_index=True).drop_duplicates(["day", "hour"])
    H["t"] = pd.to_datetime(H["day"]) .dt.tz_localize("UTC") + pd.to_timedelta(H["hour"], unit="h")
    H["spread"] = H["real"] - H["da"]
    return H.sort_values("t", ignore_index=True)


def live_shifts(H: pd.DataFrame) -> pd.DataFrame:
    """Ŝ additions on top of s_live per day: B = corr on (s − clean); A = −drift + corr on (s − Ŝ_v2r)."""
    drift = (H["clean"] - H["s_v2r"]).groupby(H["t"].dt.floor("D")).first()
    rB = daily_residuals(H["t"], H["spread"], H["clean"])
    r2r = daily_residuals(H["t"], H["spread"], H["s_v2r"])
    out = {}
    for d in drift.index:
        row = {"live": 0.0, "v2r": -drift[d]}
        for w in WS:
            for lag in LAGS:
                row[f"B{w:g}_L{lag}"] = correction(rB, d, N, lag, w, CAP)
                row[f"A{w:g}_L{lag}"] = -drift[d] + correction(r2r, d, N, lag, w, CAP)
        out[d] = row
    return pd.DataFrame.from_dict(out, orient="index")


def run_live(paths: list[str]) -> dict:
    from research.shadow_eval import evaluate as se
    from research.sizing.overlay_tilt import settle as ot_settle
    H = live_frames(paths)
    sh = live_shifts(H)
    res = {}
    for L in (60.0, 180.0):
        for v in variant_names():
            p = {}
            for d, g in H.groupby(H["t"].dt.floor("D")):
                a = sh.loc[d, v]
                p[d] = sum(ot_settle(se.book(float(s + a), ref, L, 10), da, real, own)
                           for s, ref, da, real, own in zip(g["s_live"], g["ref"], g["da"], g["real"], g["own"]))
            res[(v, L)] = pd.Series(p)
    n_on = {v: int((sh[v].abs() > 0).sum()) for v in sh.columns}
    print(f"live replay {len(sh)} days {sh.index.min().date()}..{sh.index.max().date()}; days with nonzero shift: {n_on}")
    print("mean shift:", sh.mean().round(2).to_dict())
    report(res, "live replay")
    return res


# ---------- self-check ----------
def self_check(hours: list[str], daily: list[str]) -> bool:
    ok = True
    rng = np.random.default_rng(0)
    # 1) no look-ahead: corrupt every hour dated ≥ D−lag+1 (incl. a +1 day shift of the data) → same correction
    days = pd.date_range("2024-01-01", periods=60, freq="D", tz="UTC")
    t = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d in days for h in range(24)])
    sp, sv = pd.Series(rng.normal(5, 20, len(t)), index=t), pd.Series(rng.normal(0, 10, len(t)), index=t)
    r = daily_residuals(t, sp.to_numpy(), sv.to_numpy())
    bad = 0
    for D in days[20:]:
        for lag in LAGS:
            c0 = correction(r, D, N, lag, 1.0, CAP)
            fut = t >= D - pd.Timedelta(days=lag - 1)
            sp2 = sp.copy()
            sp2[fut] = sp.shift(-24)[fut].fillna(0) + 50  # data moved +1 day earlier and biased
            c1 = correction(daily_residuals(t, sp2.to_numpy(), sv.to_numpy()), D, N, lag, 1.0, CAP)
            sp3 = sp.copy()
            sp3[(t >= D - pd.Timedelta(days=lag)) & ~fut] += 50  # the newest allowed day must matter
            c2 = correction(daily_residuals(t, sp3.to_numpy(), sv.to_numpy()), D, N, lag, 1.0, CAP)
            bad += (c0 != c1) or (c0 == c2)
    print(f"[{'PASS' if bad == 0 else 'FAIL'}] no look-ahead: {bad} violations over {len(days[20:]) * len(LAGS)} (day, lag)")
    ok &= bad == 0
    # 2) short / missing history → 0; clip
    e = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
    z = [correction(e, days[30], N, 3, 1.0, CAP), correction(r.iloc[:3], days[30], N, 3, 1.0, CAP),
         correction(r, days[30], 0, 3, 1.0, CAP)]
    big = correction(r * 0 + 1000, days[30], N, 3, 1.0, CAP)
    g = all(x == 0.0 for x in z) and big == CAP
    print(f"[{'PASS' if g else 'FAIL'}] empty/short history and N=0 → 0 {z}; clip → {big}")
    ok &= g
    # 3) switch off = identical book (archive engine: N=0 → shift equals live drift exactly)
    for f in daily:  # archive shifts.csv: switch off (N=0) on every day → book input bit-identical to live
        sh = pd.read_csv(f, index_col=0, parse_dates=True)
        rr = pd.Series(rng.normal(0, 30, len(sh)), index=pd.DatetimeIndex(sh.index))
        off = np.array([d + correction(rr, D, 0, 3, 1.0, CAP) for D, d in zip(rr.index, sh["live"])])
        g = np.array_equal(off, sh["live"].to_numpy()) and np.array_equal(sh["v2r"].to_numpy(), np.zeros(len(sh)))
        print(f"[{'PASS' if g else 'FAIL'}] switch off → Ŝ shift identical to live on {len(sh)} archive days ({f})")
        ok &= bool(g)
    # 4) live replay reproduces logged pnl
    for p in hours:
        dp = Path(p).with_name("daily.parquet")
        R = pd.read_parquet(dp)
        rp = R[R.variant.isin(["repro_actual", "logged"])].pivot(index="day", columns="variant", values="pnl").dropna()
        c = rp.corr().iloc[0, 1]
        m0, m1 = rp["repro_actual"].mean(), rp["logged"].mean()
        g = c > 0.99 and abs(m0 - m1) <= 0.05 * max(abs(m1), 100)
        print(f"[{'PASS' if g else 'FAIL'}] live replay {dp.parent.name}: {len(rp)} d, corr {c:.3f}, "
              f"repro {m0:,.0f} vs logged {m1:,.0f} €/d")
        ok &= bool(g)
    print("SELF-CHECK", "PASS" if ok else "FAIL")
    return bool(ok)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", choices=["archive", "live"])
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument("--hours", nargs="*", default=[])
    ap.add_argument("--daily", nargs="*", default=[])
    ap.add_argument("--out", type=Path, default=Path("/tmp/resid/arch"))
    ap.add_argument("--procs", type=int, default=10)
    a = ap.parse_args()
    if a.self_check:
        sys.exit(0 if self_check(a.hours, a.daily) else 1)
    if a.mode == "archive":
        run_archive(a.out, a.procs)
    elif a.mode == "live":
        run_live(a.hours)


if __name__ == "__main__":
    main()
