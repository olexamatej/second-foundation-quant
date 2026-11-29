"""Tasks 2–3: gate-legal crowd correction Ŝ_adj = Ŝ − slope·F̂(hour) vs the live v2rs baseline.

F̂(hour) = bot/_v3_crowd.flow_profile, walk-forward over cached curve days ≤ D−2 (out/hours.csv from flow.py; every
cached round has a 20 MW limit). Live Ŝ from v2rb_shat.jsonl, sides/spreads from pnl.jsonl.

Baseline signal e = side_live·|Ŝ_live| (keeps the recorded live side in every hour). Variant e' = e − slope·m·F̂.
PnL model at limit L: q = min(L, |e|/(2K)), pnl = q·(sign(e)·spread − K·q), K = 0.028 €/MWh/MW self-impact, full fill.
Worlds: W0 = crowd as recorded (spreads untouched, F̂ at 20 MW size, m = 1);
        W1 = crowd scales with the limit, m = L/20: spread_L = spread − slope·F̂·(m − 1) (model-assumed, not evidence).
  .venv/bin/python research/crowd_live/eval.py [/tmp/sfx/snap]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/scripts/live_impact"))
from analyze import day_cluster_se  # noqa: E402
from bot._v3_crowd import flow_profile  # noqa: E402

OUT = HERE / "out"
K = 0.028
LIMITS = (20.0, 60.0, 180.0)
HOLD = 0.30


def load_live(snap: Path) -> pd.DataFrame:
    by = {}
    for line in (snap / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by") and r["strategy"].startswith("v2"):
            by.setdefault(r["day"], []).append(r)
    rows = []
    for day, rs in by.items():
        r = max(rs, key=lambda x: x.get("submitted_utc", ""))
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            rows.append(dict(t=pd.Timestamp(f"{day}T{h['hour']}:00", tz="UTC"), day=day, hour=int(h["hour"]),
                             strategy=r["strategy"], side=1.0 if h["side"] == "buy" else -1.0,
                             spread=h["realised"] - h["da"], pnl_live=h["pnl"]))
    x = pd.DataFrame(rows).set_index("t").sort_index()
    s = pd.DataFrame([json.loads(l) for l in (snap / "v2rb_shat.jsonl").read_text().splitlines() if l.strip()])
    s.index = pd.to_datetime(s.delivery_utc, utc=True)
    s = s[~s.index.duplicated(keep="last")].s_hat
    x["s_hat"] = s.reindex(x.index)
    return x.dropna(subset=["s_hat"])


def _hours() -> pd.DataFrame:
    h = pd.read_csv(OUT / "hours.csv", index_col=0)
    h.index = pd.to_datetime(h.index, utc=True)
    return h


def flow_hat(x: pd.DataFrame, col: str, window_days: int | None = None) -> np.ndarray:
    """Walk-forward F̂ per evaluated hour: flow_profile over cached days ≤ D−2 (optionally only the last N of them)."""
    h = _hours()
    h["day"] = pd.to_datetime(h["day"])
    h["limit_mw"] = 20.0  # every cached round has a 20 MW limit (status.json order_limits)
    past = h.rename(columns={col: "others_mw"})[["day", "hour", "others_mw", "limit_mw"]].dropna()
    out = np.full(len(x), np.nan)
    for day in sorted(x.day.unique()):
        D = pd.Timestamp(day)
        p = past if window_days is None else past[past.day >= D - pd.Timedelta(days=window_days + 1)]
        F = flow_profile(p, D, 20.0)
        m = (x.day == day).to_numpy()
        out[m] = x.hour[m].map(F).to_numpy(float)
    return out


def actual_flow(x: pd.DataFrame, col: str) -> np.ndarray:
    return _hours()[col].reindex(x.index).to_numpy(float)


def pnl(e: np.ndarray, spread: np.ndarray, L: float) -> np.ndarray:
    q = np.minimum(L, np.abs(e) / (2 * K))
    return q * (np.sign(e) * spread - K * q)


def tstat(v: pd.Series) -> float:
    sd = v.std(ddof=1)
    return float(v.mean() / sd * np.sqrt(len(v))) if len(v) > 1 and sd > 0 else 0.0


def evaluate(x: pd.DataFrame, f: np.ndarray, slope: float, L: float, world: str) -> dict:
    m = L / 20.0 if world == "W1" else 1.0
    f = np.nan_to_num(np.asarray(f, float))
    sp = x.spread.to_numpy(float) - (slope * f * (m - 1.0) if world == "W1" else 0.0)
    e = x.side.to_numpy() * np.abs(x.s_hat.to_numpy(float))
    e2 = e - slope * m * f
    dh = pnl(e2, sp, L) - pnl(e, sp, L)
    days_arr = x.day.to_numpy()
    d = pd.Series(dh).groupby(days_arr).sum()
    base = pd.Series(pnl(e, sp, L)).groupby(days_arr).sum()
    days = sorted(d.index)
    cut = days[int(round(len(days) * (1 - HOLD)))]
    ho, ins = d[d.index >= cut], d[d.index < cut]
    ev = x.hour.between(17, 23).to_numpy()
    dev = pd.Series(dh[ev]).groupby(days_arr[ev]).sum()
    evl = dev[dev.index >= "2025-04-14"]
    return dict(L=L, world=world, days=len(d), base_eur_d=base.mean(), delta_eur_d=d.mean(), t=tstat(d),
                pos_pct=100 * (d > 0).mean(), early_t=tstat(ins), hold_from=cut, hold_days=len(ho),
                hold_delta=ho.mean(), hold_t=tstat(ho), evening_delta=dev.mean(), evening_t=tstat(dev),
                eve_since0414=evl.mean(), eve_since0414_t=tstat(evl), flips=int((np.sign(e2) != np.sign(e)).sum()))


def _sl(y: np.ndarray, f: np.ndarray, days: np.ndarray) -> str:
    ok = np.isfinite(y) & np.isfinite(f)
    y, f, days = y[ok], f[ok], days[ok]
    b = np.linalg.lstsq(np.c_[np.ones(len(y)), f], y, rcond=None)[0]
    se = day_cluster_se(y, f[:, None], days)[1]
    yd = y - pd.Series(y).groupby(days).transform("mean").to_numpy()
    fd = f - pd.Series(f).groupby(days).transform("mean").to_numpy()
    bfe = float(fd @ yd / (fd @ fd))
    sefe = day_cluster_se(yd, fd[:, None], days)[1]
    return f"pooled {b[1]:+.4f} ± {se:.4f} | day-FE {bfe:+.4f} ± {sefe:.4f} (n {len(y)}, G {len(np.unique(days))})"


def live_resid_test(x: pd.DataFrame, fh: np.ndarray, fa: np.ndarray) -> str:
    """Does the live Ŝ error (spread − Ŝ) load on crowd flow? Cluster-by-day SE. Theory slope −0.0195."""
    y = (x.spread - x.s_hat).to_numpy(float)
    d = x.day.to_numpy()
    ev = x.hour.between(17, 23).to_numpy()
    out = []
    for name, m in (("all", np.ones(len(x), bool)), ("< 04-14", d < "2025-04-14"), (">= 04-14", d >= "2025-04-14"),
                    ("evening 17-23 >= 04-14", ev & (d >= "2025-04-14"))):
        out.append(f"(spread − Ŝ) ~ F̂ walk-fwd [{name}]: {_sl(y[m], fh[m], d[m])}")
        out.append(f"(spread − Ŝ) ~ F actual   [{name}]: {_sl(y[m], fa[m], d[m])}")
    g = x.assign(err=x.spread - x.s_hat, F=fa, F_hat=fh, period=np.where(d >= "2025-04-14", ">=04-14", "<04-14"))
    g = g.groupby(["period", "hour"])[["spread", "err", "F", "F_hat", "side"]].mean().round(1)
    out.append("hourly means by period:\n" + g.unstack("hour").round(1).to_string())
    return "\n".join(out)


def main() -> None:
    snap = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/sfx/snap")
    x = load_live(snap)
    tot, lim = flow_hat(x, "others"), flow_hat(x, "others_lim")
    fa = actual_flow(x, "others")
    # pre-registered variants (4). C uses the Jan–Feb pooled slope (data before every evaluated day).
    V = {"A_theory_total": (0.0195, tot), "B_theory_limonly": (0.0195, lim),
         "C_janfeb_slope_total": (0.0071, tot), "D_theory_total_trail14": (0.0195, flow_hat(x, "others", 14))}
    rows = [dict(variant=n, **evaluate(x, f, sl, L, w)) for n, (sl, f) in V.items() for L in LIMITS
            for w in ("W0", "W1") if not (w == "W1" and L == 20.0)]
    T = pd.DataFrame(rows)
    sm = (x.strategy == "v2rs").to_numpy()
    T2 = pd.DataFrame([dict(variant=n, **evaluate(x[sm], f[sm], sl, L, "W0")) for n, (sl, f) in V.items() for L in LIMITS])
    orc = pd.DataFrame([dict(variant="ORACLE_actual_F", **evaluate(x, fa, 0.0195, L, "W0")) for L in LIMITS])
    OUT.mkdir(exist_ok=True)
    T.to_csv(OUT / "eval.csv", index=False)
    T2.to_csv(OUT / "eval_v2rs_only.csv", index=False)
    orc.to_csv(OUT / "eval_oracle.csv", index=False)
    ok = np.isfinite(fa)
    head = (f"live days with Ŝ: {x.day.min()}..{x.day.max()} ({x.day.nunique()}, strategies "
            f"{x.groupby('strategy').day.nunique().to_dict()}), hours {len(x)}; "
            f"corr(F̂ walk-fwd, F actual) {np.corrcoef(tot[ok], fa[ok])[0, 1]:+.2f}; mean F actual {np.nanmean(fa):+.1f}, "
            f"mean F̂ {np.nanmean(tot):+.1f}\n")
    cols = ["variant", "L", "world", "days", "base_eur_d", "delta_eur_d", "t", "pos_pct", "early_t", "hold_from",
            "hold_days", "hold_delta", "hold_t", "evening_delta", "evening_t", "eve_since0414", "eve_since0414_t", "flips"]
    md = (head + "\n" + live_resid_test(x, tot, fa) + "\n\nall v2* days with Ŝ\n" + T[cols].round(2).to_string(index=False)
          + "\n\nv2rs days only (W0)\n" + T2[cols].round(2).to_string(index=False)
          + "\n\ndiagnostic upper bound, NOT gate-legal (actual same-day crowd flow)\n" + orc[cols].round(2).to_string(index=False))
    (OUT / "eval.md").write_text("```\n" + md + "\n```\n")
    print(md)


if __name__ == "__main__":
    main()
