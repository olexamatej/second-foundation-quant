"""Tasks 2–3: gate-legal crowd correction Ŝ_adj = Ŝ − slope·F̂(hour) vs the live v2rs baseline.

F̂(hour) = bot/_v3_crowd.flow_profile over the cached curve days (≤ 2025-02-17, so ≤ D−2 for every evaluated day;
the profile is frozen because no curves exist after 02-17). Live Ŝ from v2rb_shat.jsonl, sides/spreads from pnl.jsonl.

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
    x = pd.DataFrame(rows).set_index("t")
    s = pd.DataFrame([json.loads(l) for l in (snap / "v2rb_shat.jsonl").read_text().splitlines() if l.strip()])
    s.index = pd.to_datetime(s.delivery_utc, utc=True)
    s = s[~s.index.duplicated(keep="last")].s_hat
    x["s_hat"] = s.reindex(x.index)
    return x.dropna(subset=["s_hat"])


def profiles() -> dict[str, pd.Series]:
    h = pd.read_csv(OUT / "hours.csv", index_col=0)
    h["day"] = pd.to_datetime(h["day"])
    h["limit_mw"] = 20.0
    probe = pd.Timestamp("2025-03-15")
    return {c: flow_profile(h.rename(columns={c: "others_mw"})[["day", "hour", "others_mw", "limit_mw"]].dropna(),
                            probe, 20.0) for c in ("others", "others_lim")}


def pnl(e: np.ndarray, spread: np.ndarray, L: float) -> np.ndarray:
    q = np.minimum(L, np.abs(e) / (2 * K))
    return q * (np.sign(e) * spread - K * q)


def tstat(v: pd.Series) -> float:
    sd = v.std(ddof=1)
    return float(v.mean() / sd * np.sqrt(len(v))) if sd > 0 else 0.0


def evaluate(x: pd.DataFrame, F: pd.Series, slope: float, L: float, world: str) -> dict:
    m = L / 20.0 if world == "W1" else 1.0
    f = x.hour.map(F).to_numpy(float)
    sp = x.spread.to_numpy(float) - (slope * f * (m - 1.0) if world == "W1" else 0.0)
    e = x.side.to_numpy() * np.abs(x.s_hat.to_numpy(float))
    e2 = e - slope * m * f
    d = pd.Series(pnl(e2, sp, L) - pnl(e, sp, L)).groupby(x.day.to_numpy()).sum()
    base = pd.Series(pnl(e, sp, L)).groupby(x.day.to_numpy()).sum()
    days = sorted(d.index)
    cut = days[int(round(len(days) * (1 - HOLD)))]
    ho, ins = d[d.index >= cut], d[d.index < cut]
    ev = x.hour.between(17, 23).to_numpy()
    dev = pd.Series((pnl(e2, sp, L) - pnl(e, sp, L))[ev]).groupby(x.day.to_numpy()[ev]).sum()
    return dict(L=L, world=world, days=len(d), base_eur_d=base.mean(), delta_eur_d=d.mean(), t=tstat(d),
                pos_pct=100 * (d > 0).mean(), early_delta=ins.mean(), early_t=tstat(ins),
                hold_from=cut, hold_days=len(ho), hold_delta=ho.mean(), hold_t=tstat(ho),
                evening_delta=dev.mean(), evening_t=tstat(dev), flips=int((np.sign(e2) != np.sign(e)).sum()))


def live_resid_test(x: pd.DataFrame, F: pd.Series) -> str:
    """Does the live Ŝ error (spread − Ŝ) load on the frozen F̂ hour profile? Cluster-by-day SE."""
    sys.path.insert(0, str(ROOT / "research/scripts/live_impact"))
    from analyze import day_cluster_se
    y = (x.spread - x.s_hat).to_numpy(float)
    f = x.hour.map(F).to_numpy(float)[:, None]
    b = np.linalg.lstsq(np.c_[np.ones(len(y)), f], y, rcond=None)[0]
    se = day_cluster_se(y, f, x.day.to_numpy())
    out = [f"live (spread − Ŝ) ~ F̂(hour): slope {b[1]:+.4f} ± {se[1]:.4f} (theory −0.0195), n {len(y)}, G {x.day.nunique()}"]
    for name, msk in (("< 04-14", x.day < "2025-04-14"), (">= 04-14", x.day >= "2025-04-14")):
        xx = x[msk]
        yy = (xx.spread - xx.s_hat).to_numpy(float); ff = xx.hour.map(F).to_numpy(float)[:, None]
        bb = np.linalg.lstsq(np.c_[np.ones(len(yy)), ff], yy, rcond=None)[0]
        ss = day_cluster_se(yy, ff, xx.day.to_numpy())
        out.append(f"  {name}: slope {bb[1]:+.4f} ± {ss[1]:.4f}, G {xx.day.nunique()}")
    g = x.assign(err=x.spread - x.s_hat).groupby("hour").agg(err=("err", "mean"), spread=("spread", "mean"))
    g["F_hat"] = F
    out.append("hourly mean live spread, Ŝ error, F̂:\n" + g.round(1).T.to_string())
    return "\n".join(out)


def main() -> None:
    snap = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/sfx/snap")
    x = load_live(snap)
    P = profiles()
    # pre-registered variants (3): theory slope on total flow, theory slope on limit-only flow, measured pooled slope
    V = {"A_theory_total": (0.0195, P["others"]), "B_theory_limonly": (0.0195, P["others_lim"]),
         "C_measured_total": (0.0049, P["others"])}
    rows = []
    for name, (sl, F) in V.items():
        for L in LIMITS:
            for w in ("W0", "W1"):
                if w == "W1" and L == 20.0:
                    continue
                rows.append(dict(variant=name, **evaluate(x, F, sl, L, w)))
    T = pd.DataFrame(rows)
    sub = x[x.strategy == "v2rs"]
    rows2 = [dict(variant=n, **evaluate(sub, F, sl, L, "W0")) for n, (sl, F) in V.items() for L in LIMITS]
    T2 = pd.DataFrame(rows2)
    OUT.mkdir(exist_ok=True)
    T.to_csv(OUT / "eval.csv", index=False)
    T2.to_csv(OUT / "eval_v2rs_only.csv", index=False)
    head = (f"live days with Ŝ: {x.day.min()}..{x.day.max()} ({x.day.nunique()}, strategies "
            f"{x.groupby('strategy').day.nunique().to_dict()}), hours {len(x)}\n"
            "F̂ total (others, 20 MW): " + " ".join(f"{v:+.0f}" for v in P["others"].values) + "\n"
            "F̂ limit-only: " + " ".join(f"{v:+.0f}" for v in P["others_lim"].values) + "\n")
    cols = ["variant", "L", "world", "days", "base_eur_d", "delta_eur_d", "t", "pos_pct", "early_t", "hold_from",
            "hold_days", "hold_delta", "hold_t", "evening_delta", "evening_t", "flips"]
    md = (head + "\n" + live_resid_test(x, P["others"]) + "\n\nall v2* days with Ŝ\n" + T[cols].round(2).to_string(index=False)
          + "\n\nv2rs days only (W0)\n" + T2[cols].round(2).to_string(index=False))
    (OUT / "eval.md").write_text("```\n" + md + "\n```\n")
    print(md)


if __name__ == "__main__":
    main()
