"""Monte Carlo of the rest of the game -> P(we finish 1st).

Start: published cumulative PnL through the last complete live day (teams_all.json).
Calendar: 20 MW until ROUND 211 (~2025-07-29), 480 rounds @60, 720 @180 (1411 total, no pauses).
Each future day of calendar month m draws a 5-day block from history days of month m (2023-07..2024-12,
paired: our v2rs and every rival proxy take the SAME historical days -> correlation kept). Rival self-impact is in the
DA-curve engine (market order |pos|*L); the crowd of several full sellers clearing together is NOT (see sf-crowd-180).

Level calibration (k multiplies the history PnL at every cap):
  H  history as is: rival k = live actual / live proxy (proxy-miss only), our k = 1
  L  live-regime: k = live actual (Jan-May 2025) / history same months (Jan-May 2024) at 20 MW, for us and rivals
Scenarios add our edge: +0, seasonal prior placeholder (+3.3k/d @180, +1.4k/d @60; sf-seasonal-summer, NOT gated),
and a sweep of EUR/MW/day.

  .venv/bin/python research/rival_proxy/mc.py [fam=d]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load import RIVALS, SHORT, teams  # noqa: E402
from monthly import daily, TEAMS  # noqa: E402

R = Path(__file__).resolve().parent / "out"
FAM = sys.argv[1] if len(sys.argv) > 1 else "d"
N = 4000
rng = np.random.default_rng(7)


def calendar(last_day: str, rounds_done: int):
    days, d = [], pd.Timestamp(last_day) + pd.Timedelta(days=1)
    for r in range(rounds_done + 1, 1412):
        L = 20 if r <= 211 else 60 if r <= 691 else 180
        days.append((d, L)); d += pd.Timedelta(days=1)
    return days


def main():
    P = teams()
    P = P[P["settled"] == 24]
    last = P.index[-1]
    cum = {SHORT.get(t, t): P[t].sum() for t in RIVALS + ["bahnaci.cz"]}
    fit = json.loads((R / "fit_live.json").read_text())
    rounds_done = len(P) + 1  # opening round = day 1 ... approx
    cal = calendar(last, rounds_done)
    Ds = {L: daily(L, FAM) for L in (20, 60, 180)}
    idx = Ds[180].index.intersection(Ds[60].index).intersection(Ds[20].index)
    for L in Ds:
        Ds[L] = Ds[L].loc[idx]
    hist_days = pd.to_datetime(pd.Index(idx))
    # level factors
    live = P.loc[P.index < "2025-06-01"]
    h20 = Ds[20][(hist_days >= "2024-01-01") & (hist_days < "2024-06-01")]
    kL = {"v2rs": live["bahnaci.cz"].sum() / h20["v2rs"].sum()}
    kH = {"v2rs": 1.0}
    for t in RIVALS:
        s = SHORT[t]
        kL[s] = live[t].sum() / h20[s].sum()
        kH[s] = fit[s]["total_k"] / fit[s][FAM]["proxy_total_k"]
    cols = ["v2rs"] + TEAMS
    arrs = {L: Ds[L][cols].values for L in Ds}
    month = hist_days.month.values
    pools = {m: np.where(np.isin(month, [m]))[0] for m in range(1, 13)}
    # draw paired day indices: 5-day contiguous blocks inside the month pool
    T = len(cal)
    mons = np.array([d.month for d, _ in cal]); Ls = np.array([L for _, L in cal])
    draws = np.empty((N, T), dtype=int)
    for i in range(T):
        pass
    for n in range(N):
        i = 0
        while i < T:
            m = mons[i]; pool = pools[m]
            st = rng.integers(0, len(pool))
            for j in range(5):
                if i >= T or mons[i] != m:
                    break
                draws[n, i] = pool[(st + j) % len(pool)]; i += 1
    out = {"start_day": last, "start_cum_k": {k: round(v / 1e3, 1) for k, v in cum.items()},
           "future_days": {str(L): int((Ls == L).sum()) for L in (20, 60, 180)},
           "end_day": str(cal[-1][0].date()), "kL": kL, "kH": kH, "fam": FAM}
    res = {}
    for cal_name, k in (("H", kH), ("L", kL)):
        kv = np.array([k[c] for c in cols])
        tot = np.zeros((N, len(cols)))
        by_phase = {}
        for L in (20, 60, 180):
            sel = Ls == L
            A = arrs[L][draws[:, sel]] * kv  # N x days x cols
            ph = A.sum(axis=1)
            by_phase[L] = ph
            tot += ph
        start = np.array([cum["my"]] + [cum[t] for t in TEAMS])
        days60, days180 = (Ls == 60).sum(), (Ls == 180).sum()
        for scen, add in {"v2rs": 0.0, "v2rs+season(placeholder)": 1400 * days60 + 3300 * days180}.items():
            fin = tot + start
            fin[:, 0] += add
            p1 = float((fin[:, 0] > fin[:, 1:].max(axis=1)).mean())
            res[f"{cal_name}|{scen}"] = dict(P1=round(p1, 3),
                                            med_final_M={c: round(float(np.median(fin[:, i])) / 1e6, 2) for i, c in enumerate(cols)},
                                            p10_gap_M=round(float(np.percentile(fin[:, 0] - fin[:, 1:].max(axis=1), 10)) / 1e6, 2))
        # edge sweep EUR/MW/day added to us at 60/180
        sweep = {}
        for e in (-60, -40, -20, -10, 0, 10, 20, 40):
            fin = tot + start
            fin[:, 0] += e * (60 * days60 + 180 * days180)
            sweep[e] = round(float((fin[:, 0] > fin[:, 1:].max(axis=1)).mean()), 3)
        res[f"{cal_name}|edge_sweep_EUR_per_MW_day"] = sweep
        res[f"{cal_name}|per_day_mean_k"] = {f"{L}": {c: round(float(by_phase[L][:, i].mean() / max((Ls == L).sum(), 1)) / 1e3, 2)
                                                   for i, c in enumerate(cols)} for L in (60, 180)}
    out["results"] = res
    (R / f"mc_{FAM}.json").write_text(json.dumps(out, indent=1, default=float))
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
