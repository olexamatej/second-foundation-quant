"""Live 60 MW diagnosis: where our PnL comes from, day by day and hour by hour, vs the 20 MW phase and the leaders.

Read-only. Inputs (fetch.sh, not committed): data/vm/{pnl,v2rb_shat}.jsonl (copies of the VM live logs),
data/teams_all.json (dashboard /api/agent/v1/teams?days=all), data/teamday_<day>.json (/api/teams/day).

  uv run python -I research/live60_diag/diag.py               # report
  uv run python -I research/live60_diag/diag.py --self-check  # PASS/FAIL: per-day decomposition == dashboard PnL

Identity per hour h (pay-as-clear, every filled tranche earns realised − DA):
  pnl_h = net_h · s_h,  net_h = Σ side·filled,  s_h = realised_h − DA_h
  day   = right-side part (sign(net)=sign(s)) + wrong-side part.
Unfilled counterfactual = Σ side·(mw − filled)·s at the same DA (no impact): > 0 means limits cost money.
Own DA impact (estimate, not in the identity): K·Σ net_h² with K_DA live 0.0078 €/MWh per MW (research/live_impact).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
K_DA_LIVE = 0.0078
LEADERS = ["aLLMighty aLLMonds", "gex", "Els Quantre Fantàstics", "Gaians", "Margin Call Me"]
US = "bahnaci.cz"
TOL = 0.01  # EUR per day


def rounds(path: Path) -> dict[str, dict]:
    """Last non-voided revision per day (same rule as pnl_watch / dashboard)."""
    by: dict[str, dict] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("voided_by"):
            continue
        if r["day"] not in by or r.get("submitted_utc", "") >= by[r["day"]].get("submitted_utc", ""):
            by[r["day"]] = r
    return by


def tranches(by: dict[str, dict]) -> pd.DataFrame:
    rows = []
    for day, r in by.items():
        for h in r["hours"]:
            sg = 1.0 if h["side"] == "buy" else -1.0
            rows.append(dict(day=day, hour=int(h["hour"]), side=h["side"], sg=sg, price=h["price"], mw=float(h["mw"]),
                             filled=float(h.get("filled") or 0.0), da=h.get("da"), rp=h.get("realised"),
                             pnl=float(h.get("pnl") or 0.0), strategy=r.get("strategy")))
    return pd.DataFrame(rows)


def shat(path: Path) -> pd.Series:
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    d = pd.DataFrame(rows).drop_duplicates("delivery_utc", keep="last")
    t = pd.to_datetime(d.delivery_utc, utc=True)
    return pd.Series(d.s_hat.values, index=pd.MultiIndex.from_arrays([t.dt.strftime("%Y-%m-%d"), t.dt.hour]))


def hourly(T: pd.DataFrame) -> pd.DataFrame:
    T = T.dropna(subset=["da", "rp"]).copy()
    T["s"] = T.rp - T.da
    T["net"] = T.sg * T.filled
    T["unf"] = T.sg * (T.mw - T.filled)
    g = T.groupby(["day", "hour"])
    H = pd.DataFrame(dict(net=g.net.sum(), pnl=g.pnl.sum(), s=g.s.first(), unf=g.unf.sum(),
                          mw_buy=g.apply(lambda x: x.mw[x.sg > 0].sum()), mw_sell=g.apply(lambda x: x.mw[x.sg < 0].sum()),
                          f_buy=g.apply(lambda x: x.filled[x.sg > 0].sum()), f_sell=g.apply(lambda x: x.filled[x.sg < 0].sum())))
    H["unf_cf"] = H.unf * H.s
    H["right"] = np.sign(H.net) * np.sign(H.s) > 0
    H["wrong"] = np.sign(H.net) * np.sign(H.s) < 0
    return H


def tstat(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 1 and x.std() > 0 else float("nan")


def boot(x: np.ndarray, n: int = 10000, seed: int = 0, block: int = 1) -> tuple[float, float]:
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    k = int(np.ceil(len(x) / block))
    st = rng.integers(0, len(x) - block + 1, size=(n, k))
    idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, : len(x)]
    m = x[idx].mean(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def dash() -> tuple[pd.DataFrame, pd.DataFrame]:
    t = json.loads((DATA / "teams_all.json").read_text())
    D = pd.DataFrame(t["daily"]).set_index("day")
    teams: dict[str, pd.Series] = {}
    for f in sorted(DATA.glob("teamday_*.json")):
        d = json.loads(f.read_text())
        if not d.get("complete"):
            continue
        for x in d["teams"]:
            teams.setdefault(x["team_name"], {})[d["day"]] = x["pnl_eur"]
    return D, pd.DataFrame(teams)


def self_check() -> int:
    by = rounds(DATA / "vm/pnl.jsonl")
    T = tranches(by)
    ours = T.groupby("day").pnl.sum()
    H = hourly(T)
    decomp = H.groupby(level=0).apply(lambda g: (g.net * g.s).sum())
    D, _ = dash()
    D = D[D.complete.astype(bool)]
    uid = json.loads((DATA / "teams_all.json").read_text())["our_team"]["team_id"]
    common = sorted(set(D.index) & set(ours.index))
    bad = []
    for d in common:
        pp = D.at[d, "published_pnl_eur"]
        pub = float(pp[uid]) if isinstance(pp, dict) and uid in pp else float("nan")  # published per-team map, our id
        e1, e2 = abs(ours[d] - pub), abs(decomp.get(d, np.nan) - pub)
        if not (e1 <= TOL and e2 <= TOL):
            bad.append((d, round(ours[d], 2), round(decomp.get(d, np.nan), 2), round(pub, 2)))
    s60 = [d for d in common if D.at[d, "cap_mw"] >= 60]
    tot = sum(ours[d] for d in s60), sum(D.at[d, "our_pnl_eur"] for d in s60)
    print(f"days compared {len(common)} (60 MW: {len(s60)}), max |pnl.jsonl − dashboard| and |Σnet·s − dashboard| ≤ {TOL} EUR")
    print(f"60 MW sum: decomposition {tot[0]:,.2f}  dashboard {tot[1]:,.2f}")
    for b in bad[:10]:
        print("  MISMATCH day, pnl.jsonl, Σnet·s, dashboard:", b)
    ok = not bad and len(s60) > 0
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


def report() -> None:
    by = rounds(DATA / "vm/pnl.jsonl")
    T = tranches(by)
    H = hourly(T)
    S = shat(DATA / "vm/v2rb_shat.jsonl")
    H["shat"] = S.reindex(H.index).values
    D, TM = dash()
    D = D[D.complete.astype(bool)]
    cap = D.cap_mw
    d60 = [d for d in D.index if cap[d] >= 60 and d in H.index.get_level_values(0)]
    d20 = [d for d in D.index if cap[d] == 20 and d >= "2025-06-01" and d in H.index.get_level_values(0)]

    def daytab(days):
        G = H.loc[days]
        g = G.groupby(level=0)
        out = pd.DataFrame(dict(
            pnl=g.pnl.sum(), right=g.apply(lambda x: (x.net * x.s)[x.right].sum()), wrong=g.apply(lambda x: (x.net * x.s)[x.wrong].sum()),
            hit_h=g.apply(lambda x: x.right.sum() / max(1, (x.right | x.wrong).sum())),
            mwh=g.apply(lambda x: x.net.abs().sum()), net=g.net.sum(),
            fill_buy=g.apply(lambda x: x.f_buy.sum() / x.mw_buy.sum() if x.mw_buy.sum() else np.nan),
            fill_sell=g.apply(lambda x: x.f_sell.sum() / x.mw_sell.sum() if x.mw_sell.sum() else np.nan),
            unf_cf=g.unf_cf.sum(), imp=g.apply(lambda x: K_DA_LIVE * (x.net ** 2).sum()),
            fullside=g.apply(lambda x: abs(x.s.sum()) * cap[x.name]),
            shat_hit=g.apply(lambda x: (np.sign(x.shat) == np.sign(x.s)).mean()),
            corr=g.apply(lambda x: np.corrcoef(x.shat, x.s)[0, 1] if x.shat.std() > 0 else np.nan),
            daysign_ok=g.apply(lambda x: np.sign(x.shat.sum()) == np.sign(x.s.sum()))))
        out["strategy"] = [by[d]["strategy"] for d in out.index]
        return out

    A, B = daytab(d60), daytab(d20)
    pd.set_option("display.width", 220)
    print(f"=== 60 MW days {d60[0]}..{d60[-1]} (n={len(d60)}) ===")
    print(A.drop(columns="strategy").round(2).to_string())
    for name, X, c in (("60 MW", A, 60), ("20 MW (from 06-01) ×3", B, 20)):
        k = 60 / c
        x = X.pnl.values * k
        print(f"\n{name}: mean {x.mean():,.0f}/d  t {tstat(x):.2f}  boot95 {boot(x)}  hit_h {X.hit_h.mean():.3f}  "
              f"Ŝ-hit {X.shat_hit.mean():.3f}  corr(Ŝ,s) {X['corr'].mean():.3f}  daysign_ok {X.daysign_ok.mean():.2f}  "
              f"MWh/d {X.mwh.mean() * k:,.0f}  right {X.right.mean() * k:,.0f}  wrong {X.wrong.mean() * k:,.0f}  "
              f"unf_cf {X.unf_cf.mean() * k:,.0f}  ownDA≈ {X.imp.mean() * k * k:,.0f}  fill b/s {X.fill_buy.mean():.2f}/{X.fill_sell.mean():.2f}")
    x60, x20 = A.pnl.values, 3 * B.pnl.values
    se = np.sqrt(x60.var(ddof=1) / len(x60) + x20.var(ddof=1) / len(x20))
    print(f"\n60 MW − 3×20 MW: {x60.mean() - x20.mean():,.0f}/d  Welch t {(x60.mean() - x20.mean()) / se:.2f}")
    # hour-level: does sizing at 60 MW waste edge? PnL per |Ŝ| bucket.
    G = H.loc[d60].copy()
    G["q"] = pd.cut(G.shat.abs(), [0, 5, 10, 20, 40, 1e9])
    print("\n60 MW by |Ŝ| bucket: hours, hit, mean |net|, PnL/h, Σ PnL")
    print(G.groupby("q", observed=True).apply(lambda x: pd.Series(dict(n=len(x), hit=(np.sign(x.shat) == np.sign(x.s)).mean(),
          net=x.net.abs().mean(), pnl_h=x.pnl.mean(), tot=x.pnl.sum()))).round(2).to_string())
    print("\n60 MW by hour UTC: Σ PnL, hit")
    print(G.groupby(level=1).apply(lambda x: pd.Series(dict(pnl=x.pnl.sum(), hit=x.right.sum() / max(1, (x.right | x.wrong).sum())))).round(2).T.to_string())
    # strategy label split
    print("\n60 MW by strategy label: days, mean, t")
    for s, g in A.groupby("strategy"):
        print(f"  {s}: {len(g)}  {g.pnl.mean():,.0f}  {tstat(g.pnl.values):.2f}")
    # vs leaders (paired)
    TM = TM.reindex(d60)
    print("\n60 MW teams: mean/d, t, paired Δ(us − team) mean, t, boot95")
    us = TM[US].values
    for n in TM.mean().sort_values(ascending=False).index[:8].tolist() + ([US] if US not in TM.mean().sort_values(ascending=False).index[:8] else []):
        x = TM[n].values
        dlt = us - x
        print(f"  {n[:24]:24s} {x.mean():8,.0f} t {tstat(x):5.2f}   Δ {dlt.mean():8,.0f} t {tstat(dlt) if n != US else 0:5.2f} {boot(dlt) if n != US else ''}")
    # what a constant sign rule gives (lag-1 / full side benchmarks)
    s_day = G.groupby(level=0).s.sum()
    lag1 = np.sign(s_day.shift(1)).fillna(0) * s_day * 60
    print(f"\nbenchmarks 60 MW: oracle day-side {(s_day.abs() * 60).mean():,.0f}/d; lag-1 day sign full side {lag1.mean():,.0f}/d t {tstat(lag1.values[1:]):.2f}; "
          f"Ŝ-day-sign full side {(np.sign(G.groupby(level=0).shat.sum()) * s_day * 60).mean():,.0f}/d; "
          f"Ŝ-hour-sign full side {(np.sign(G.shat) * G.s * 60).groupby(level=0).sum().mean():,.0f}/d")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    if a.self_check:
        sys.exit(self_check())
    report()


if __name__ == "__main__":
    main()
