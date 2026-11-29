"""Per-hour hit/PnL of the live signal on history and live, plus pre-registered night-hour variants.

  .venv/bin/python research/sf60_diag/hours/hours.py /tmp/sfh   (dir with pnl.jsonl, v2rb_shat.jsonl)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
NIGHT = [20, 21, 22, 23, 0, 1, 2, 3, 4, 5]
KS = (0.0087, 0.02, 0.028)


def load_hist() -> pd.DataFrame:
    x = pd.concat([pd.read_parquet(ROOT / f"research/hour_block/out/h_{v}.parquet") for v in "abc"])
    x = x[x["variant"] == "base"].rename(columns={"net": "q"})
    return x[["day", "hour", "mw", "q", "pnl", "spread", "s"]].reset_index(drop=True)


def load_live(d: Path) -> pd.DataFrame:
    by = {}
    for line in (d / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            by[r["round"]] = r
    rounds = {r["day"]: r for r in sorted(by.values(), key=lambda x: (x["day"], x.get("submitted_utc", "")))}
    rows = []
    for day, r in rounds.items():
        if not r["strategy"].startswith("v2"):
            continue
        mw = 60.0 if r["n_orders"] > 48 else 20.0
        acc: dict[int, list] = {}
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            a = acc.setdefault(int(h["hour"]), [0.0, 0.0, h["realised"] - h["da"], 0.0])
            sg = 1.0 if h["side"] == "buy" else -1.0
            a[0] += sg * h["filled"]
            a[1] += h["pnl"]
            a[3] += sg * h["mw"]
        rows += [(day, hr, mw, q, p, sp, so) for hr, (q, p, sp, so) in acc.items()]
    x = pd.DataFrame(rows, columns=["day", "hour", "mw", "q", "pnl", "spread", "ordered"])
    st = pd.DataFrame([json.loads(s) for s in (d / "v2rb_shat.jsonl").read_text().splitlines() if s.strip()])
    t = pd.to_datetime(st["delivery_utc"], utc=True)
    st = st.assign(day=t.dt.strftime("%Y-%m-%d"), hour=t.dt.hour).drop_duplicates(["day", "hour"], keep="last")
    return x.merge(st[["day", "hour", "s_hat"]].rename(columns={"s_hat": "s"}), on=["day", "hour"], how="left")


def conf_mask(x: pd.DataFrame) -> np.ndarray:
    """True where a night hour is kept: |Ŝ| ≥ trailing-60-day median |Ŝ| of that hour (days ≤ D−1)."""
    a = x.pivot_table(index="day", columns="hour", values="s", aggfunc="first").abs().sort_index()
    thr = a.rolling(60, min_periods=10).median().shift(1)
    th = thr.stack().rename("thr").reset_index()
    m = x[["day", "hour", "s"]].merge(th, on=["day", "hour"], how="left")
    keep = ~(m["s"].abs() < m["thr"]).to_numpy()  # NaN Ŝ/thr → keep (no info, trade as base)
    return keep | ~x["hour"].isin(NIGHT).to_numpy()


def deltas(x: pd.DataFrame, k: float) -> dict[str, np.ndarray]:
    n = x["hour"].isin(NIGHT).to_numpy()
    p, q = x["pnl"].to_numpy(float), x["q"].to_numpy(float)
    keep = conf_mask(x)
    return {"skip_night": np.where(n, -p, 0.0),
            "half_night": np.where(n, -p / 2 + k * q * q / 4, 0.0),
            "conf_night": np.where(keep, 0.0, -p)}


def tstat(v: pd.Series) -> float:
    s = v.std(ddof=1)
    return float(v.mean() / s * np.sqrt(len(v))) if len(v) > 1 and s > 0 else 0.0


def per_hour(x: pd.DataFrame) -> pd.DataFrame:
    tr = x[x["q"].abs() > 1e-9]
    g = tr.assign(hit=np.sign(tr["q"]) == np.sign(tr["spread"]),
                  buy=tr["q"] > 0).groupby("hour")
    return pd.DataFrame({"n": g.size(), "hit": g["hit"].mean().round(3), "buy_frac": g["buy"].mean().round(2),
                         "pnl_k": (g["pnl"].sum() / 1e3).round(1), "pnl_per_h": g["pnl"].mean().round(0),
                         "mean_spread": g["spread"].mean().round(1)})


def block(x: pd.DataFrame) -> str:
    n = x["hour"].isin(NIGHT)
    d = x.assign(night=n).groupby(["day", "night"])["pnl"].sum().unstack(fill_value=0.0)
    tr = x[x["q"].abs() > 1e-9]
    hit = (np.sign(tr["q"]) == np.sign(tr["spread"])).groupby(tr["hour"].isin(NIGHT)).mean()
    return (f"days {len(d)}  night pnl {d[True].sum()/1e3:.1f}k (daily t {tstat(d[True]):.2f}, hit {hit.get(True, np.nan):.3f})"
            f"  day pnl {d[False].sum()/1e3:.1f}k (t {tstat(d[False]):.2f}, hit {hit.get(False, np.nan):.3f})")


def months(x: pd.DataFrame) -> str:
    n = x["hour"].isin(NIGHT)
    m = x[n].groupby(x["day"].str[:7])["pnl"].sum()
    return f"night pnl by month: +{(m > 0).sum()} / −{(m < 0).sum()}  " + " ".join(f"{k[2:]}:{v/1e3:+.0f}" for k, v in m.items())


def gate(x: pd.DataFrame, label: str) -> list[str]:
    out = []
    for v in ("skip_night", "half_night", "conf_night"):
        cells = []
        for k in KS:
            dd = pd.Series(deltas(x, k)[v]).groupby(x["day"].to_numpy()).sum()
            top5 = dd.drop(dd.nlargest(5).index).sum()
            mo = dd.groupby(dd.index.str[:7]).sum()
            cells.append(f"K{k}: Δ {dd.sum()/1e3:+.1f}k t {tstat(dd):+.2f} drop5 {top5/1e3:+.1f}k mo +{(mo>0).sum()}/−{(mo<0).sum()}")
        out.append(f"{label:<22} {v:<11} " + " | ".join(cells))
    return out


def main() -> None:
    live_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/sfh")
    H, L = load_hist(), load_live(live_dir)
    sets = {f"hist {m:.0f}MW": H[H["mw"] == m].reset_index(drop=True) for m in (60.0, 180.0)}
    sets["live 20MW"] = L[L["mw"] == 20].reset_index(drop=True)
    sets["live 60MW"] = L[L["mw"] == 60].reset_index(drop=True)
    rep = []
    for k, x in sets.items():
        rep += [f"## {k}  {x['day'].min()}..{x['day'].max()}", block(x), months(x), "```",
                per_hour(x).to_string(), "```", ""]
    rep += ["## Variant Δ vs base (EUR, paired daily t; half_night uses K for the q² term only)", "```"]
    for k, x in sets.items():
        rep += gate(x, k)
    rep += ["```"]
    # all-sell run diagnosis: live 60 MW per-day side mix, Ŝ_v2r sign, recomputed drift shift
    x = L[L["mw"] == 60]
    dd = x.groupby("day").agg(sell_frac=("ordered", lambda v: (v < 0).mean()), spread=("spread", "mean"),
                              s_v2r=("s", "mean"), v2r_sell=("s", lambda v: (v < 0).mean()), pnl=("pnl", "sum"))
    allL = L.copy()
    res = (allL["spread"] - allL["s"]).groupby(allL["day"]).mean().dropna()
    sh = {}
    for day in dd.index:
        r = res[res.index <= (pd.Timestamp(day) - pd.Timedelta(days=2)).strftime("%Y-%m-%d")]
        age = ((pd.Timestamp(day) - pd.to_datetime(r.index)) / pd.Timedelta(days=1)).to_numpy(float)
        w = 0.5 ** (age / 10.0)
        sh[day] = float(np.clip(0.5 * np.sum(w * r.to_numpy()) / np.sum(w), -15, 15)) if len(r) >= 5 else np.nan
    dd["shift"] = pd.Series(sh)
    dd["overlay_needed"] = np.nan  # placeholder kept explicit: wind/thermal not logged
    flips = x.assign(ex=np.sign(x["ordered"]), v=np.sign(x["s"]))
    fl = flips[flips["v"].notna()].groupby("day").apply(lambda g: float((g["ex"] != g["v"]).mean()))
    dd["flip_vs_v2r"] = fl
    rep += ["## Live 60 MW per day: executed sell share vs Ŝ_v2r sell share, recomputed drift shift", "```",
            dd.drop(columns="overlay_needed").round(2).to_string(), "```"]
    md = "\n".join(rep)
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    (out / "results.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
