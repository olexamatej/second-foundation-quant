"""Live crowd measurement across round limits (20 → 60 MW): cluster size, implied MW, DA and spread residuals vs our D̂/Ŝ.

Inputs (read-only): research/crowd180/data/teamday_*.json (fetch.sh, dashboard GET) and copies of the VM's
runs/live/{pnl,v2rb_shat,v2rd_dhat}.jsonl in --vm (scp/ssh cat, never written back).
Per hour: rS = spread − Ŝ_v2r (v2rb_shat, latest write per hour), rD = DA − D̂ (v2rd_dhat). Day level: cluster net MW
Fc = (n_fullbuy − n_fullsell) · cap. Physics: rD ≈ +0.0075·Fc (DA), rS ≈ −(0.0075 + k_real)·Fc.

  .venv/bin/python research/crowd180/live60.py --vm /tmp/c180live [--since 2025-04-15]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent


def latest(path: Path, col: str) -> pd.Series:
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    d = pd.DataFrame(rows)
    d["t"] = pd.to_datetime(d.delivery_utc, utc=True)
    return d.drop_duplicates("t", keep="last").set_index("t")[col]


def market(path: Path) -> pd.DataFrame:
    by = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            if r["day"] not in by or r.get("submitted_utc", "") > by[r["day"]].get("submitted_utc", ""):
                by[r["day"]] = r
    rows = []
    for day, r in by.items():
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            sgn = 1.0 if h["side"] == "buy" else -1.0
            rows.append(dict(t=pd.Timestamp(f"{day}T{h['hour']}:00", tz="UTC"), day=day, da=h["da"], rp=h["realised"],
                             own=sgn * float(h.get("filled") or 0.0), strategy=r.get("strategy")))
    m = pd.DataFrame(rows).set_index("t").sort_index()
    m["spread"] = m.rp - m.da
    return m


def teamdays() -> pd.DataFrame:
    rows = []
    for f in sorted((HERE / "data").glob("teamday_*.json")):
        d = json.loads(f.read_text())
        if not d.get("complete"):
            continue
        cl = {c["style"]: c for c in d.get("clusters", [])}
        fs = cl.get("Plný prodej", {}).get("count", 0)
        fb = cl.get("Plný nákup", {}).get("count", 0)
        names = set(cl.get("Plný prodej", {}).get("teams", []) or []) | set(cl.get("Plný nákup", {}).get("teams", []) or [])
        imp = [t.get("implied_avg_mw") for t in d["teams"] if t.get("implied_avg_mw") is not None]
        imp_cl = [t.get("implied_avg_mw") for t in d["teams"] if (t.get("cluster_size") or 0) >= 3 and t.get("implied_avg_mw") is not None]
        rows.append(dict(day=d["day"], cap=d["cap_mw"], n_fsell=fs, n_fbuy=fb, n_teams=len(d["teams"]),
                         implied_med=np.median(imp) if imp else np.nan, implied_cluster=np.mean(imp_cl) if imp_cl else np.nan,
                         styles=";".join(sorted({t.get("inferred_style") or "?" for t in d["teams"]}))))
    return pd.DataFrame(rows).set_index("day")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vm", type=Path, default=Path("/tmp/c180live"))
    ap.add_argument("--since", default="2025-04-15")
    a = ap.parse_args()
    m = market(a.vm / "pnl.jsonl")
    m["s_hat"] = latest(a.vm / "v2rb_shat.jsonl", "s_hat").reindex(m.index)
    m["d_hat"] = latest(a.vm / "v2rd_dhat.jsonl", "d_hat").reindex(m.index)
    m["rS"] = m.spread - m.s_hat
    m["rD"] = m.da - m.d_hat
    d = m.groupby("day").agg(spread=("spread", "mean"), rS=("rS", "mean"), rD=("rD", "mean"), own=("own", "mean"),
                             strategy=("strategy", "last"))
    d["lag1"] = np.sign(d.spread.shift(1))
    td = teamdays()
    d = d.join(td, how="inner")
    d = d[d.index >= a.since]
    d["Fc"] = (d.n_fbuy - d.n_fsell) * d.cap
    d.to_csv(HERE / "out/live60_days.csv")
    pd.set_option("display.width", 220)
    print(d[["cap", "n_fsell", "n_fbuy", "implied_med", "implied_cluster", "spread", "rS", "rD", "lag1", "Fc"]].tail(40).round(2).to_string())
    print("\nby cap × crowd side (fs = ≥3 full sellers, fb = ≥3 full buyers):")
    d["crowd"] = np.where(d.n_fsell >= 3, "sell", np.where(d.n_fbuy >= 3, "buy", "none"))
    g = d.groupby(["cap", "crowd"]).agg(days=("rS", "size"), n_fsell=("n_fsell", "mean"), n_fbuy=("n_fbuy", "mean"),
                                         implied=("implied_cluster", "mean"), Fc=("Fc", "mean"), rD=("rD", "mean"),
                                         rD_se=("rD", lambda x: x.std() / np.sqrt(len(x))), rS=("rS", "mean"),
                                         rS_se=("rS", lambda x: x.std() / np.sqrt(len(x))), spread=("spread", "mean"))
    print(g.round(2).to_string())
    for cap, x in d.groupby("cap"):
        x = x.dropna(subset=["rD", "rS", "Fc"])
        if len(x) >= 5 and x.Fc.std() > 0:
            bD = np.polyfit(x.Fc, x.rD, 1)[0]
            bS = np.polyfit(x.Fc, x.rS, 1)[0]
            print(f"cap {cap:g}: days {len(x)}, slope rD~Fc {bD:+.4f} (physics +0.0075), rS~Fc {bS:+.4f} "
                  f"(DA only −0.0075, DA+realised −0.027)")
    x = d.dropna(subset=["rD", "rS", "Fc"])
    X = np.column_stack([np.ones(len(x)), x.Fc, (x.cap > 20).astype(float)])
    for y in ("rD", "rS"):
        b, *_ = np.linalg.lstsq(X, x[y].values, rcond=None)
        e = x[y].values - X @ b
        se = np.sqrt(np.diag(np.linalg.pinv(X.T @ X)) * e.var(ddof=3))
        print(f"pooled {y} ~ Fc + cap60 dummy: Fc {b[1]:+.4f} ± {se[1]:.4f}, cap60 {b[2]:+.2f} ± {se[2]:.2f}")


if __name__ == "__main__":
    main()
