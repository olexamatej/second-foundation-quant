"""Rival behaviour from dashboard teams/day files (research/rivals_60/data, fetch.sh). Read-only.
Per team/day: m = pnl / full_buy_eur (= signed equivalent MW share of a full-day position; -1 = full sell at cap).
Prints: cluster table per day, per-team strategy summary (window), 20 vs 60 MW comparison.
  uv run python -I research/rivals_60/an.py [--last 30]
"""
import argparse, glob, json
from pathlib import Path
import numpy as np, pandas as pd

D = Path(__file__).parent / "data"


def load():
    rows, days = [], []
    for f in sorted(D.glob("teamday_*.json")):
        d = json.loads(f.read_text())
        b = d["benchmarks"]; hrs = d.get("hours") or []
        s = np.array([h["spread_eur_mwh"] for h in hrs if h.get("spread_eur_mwh") is not None])
        morning = sum(h["spread_eur_mwh"] for h in hrs if h.get("spread_eur_mwh") is not None and h["hour_utc"] < 12)
        days.append(dict(day=d["day"], cap=d["cap_mw"], complete=d.get("complete"), settled=d.get("settled_hours"),
                         fb=b["full_buy_eur"], hb=b["hourly_bias_eur"], orc=b["oracle_eur"], sum_s=s.sum(), am=morning,
                         n_h=len(s), clusters=[(c["style"], c["count"], round(c["pnl_eur"])) for c in d.get("clusters", [])]))
        for t in d["teams"]:
            rows.append(dict(day=d["day"], team=t["team_name"], pnl=t["pnl_eur"], style=t["inferred_style"],
                             match=t["matches_benchmark"], csize=t["cluster_size"], imp=t["implied_avg_mw"], rank=t["overall_rank"]))
    return pd.DataFrame(days).set_index("day"), pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--last", type=int, default=30); a = ap.parse_args()
    Dd, R = load()
    P = R.pivot(index="day", columns="team", values="pnl")
    cap = Dd.cap
    m = P.div(Dd.fb, axis=0)  # share of full buy (signed, at cap)
    FS = np.isclose(P.values, -Dd.fb.values[:, None], rtol=3e-3, atol=5)
    FB = np.isclose(P.values, Dd.fb.values[:, None], rtol=3e-3, atol=5)
    FS = pd.DataFrame(FS, index=P.index, columns=P.columns); FB = pd.DataFrame(FB, index=P.index, columns=P.columns)
    # partial scaling: |pnl| == x * |fb| for x in (1/3, 1/9) -> team traded below cap with full-day side
    lag = np.sign(Dd.sum_s.shift(1)); lag_am = np.sign(Dd.am.shift(1))
    comp = Dd.complete.fillna(False).astype(bool)
    print("fetched", (D / "fetched_at.txt").read_text().strip(), "| days", len(Dd), Dd.index[0], "..", Dd.index[-1],
          "| caps", Dd.cap.value_counts().to_dict())
    # identical-pnl clusters per day (rounded to 1 EUR)
    def idc(r):
        v = r.dropna().round(0); vc = v.value_counts(); vc = vc[vc >= 2]
        return [(int(c), int(p)) for p, c in vc.items()]
    Dd["idc"] = P.apply(idc, axis=1)
    Dd["n_fs"] = FS.sum(1); Dd["n_fb"] = FB.sum(1)
    tail = Dd.iloc[-a.last:]
    print("\nday | cap | complete/settled | sum_s | lag1 | n_fullsell n_fullbuy | identical-pnl groups (n, pnl)")
    for d, r in tail.iterrows():
        print(d, int(r.cap), int(bool(r.complete)), r.settled, round(r.sum_s), int(lag.get(d, 0) if pd.notna(lag.get(d)) else 0),
              r.n_fs, r.n_fb, r.idc)
    # per-team summary over the last window of complete days
    w = comp[comp].index[-a.last:]
    tot = R[R.day == R.day.max()].set_index("team")
    order = (P.loc[comp[comp].index].sum()).sort_values(ascending=False)
    print(f"\nteam (last {len(w)} complete days) | total k | fullsell fullbuy | side==lag1 lag1am | mean m | corr(pnl,hb) corr(pnl,fb) | corr us")
    us = "bahnaci.cz"
    for t in order.index[:14]:
        full = FS.loc[w, t] | FB.loc[w, t]; side = np.where(FS.loc[w, t], -1, 1)
        ag = (side[full] == lag[w][full]).mean() if full.sum() else np.nan
        ag2 = (side[full] == lag_am[w][full]).mean() if full.sum() else np.nan
        pw = P.loc[w, t]
        print(t[:20].ljust(20), round(order[t] / 1e3), int(FS.loc[w, t].sum()), int(FB.loc[w, t].sum()), round(ag, 2), round(ag2, 2),
              round(m.loc[w, t].mean(), 2), round(pw.corr(Dd.hb[w]), 2), round(pw.corr(Dd.fb[w]), 2), round(pw.corr(P.loc[w, us]), 2))
    # per-cap comparison: PnL per MW per day, full-side share, scale signatures
    print("\nper cap: team | days | EUR/MW/day | fullsell% fullbuy% | |m| median | m in {±1/3} share (=20MW at 60 cap)")
    for c in sorted(cap.unique()):
        dd = cap[(cap == c)].index
        dd = [x for x in dd if comp[x]] or list(dd)
        for t in order.index[:12]:
            pw = P.loc[dd, t]; mm = m.loc[dd, t]
            third = np.isclose(mm.abs(), 1 / 3, atol=0.01).mean()
            print(int(c), t[:20].ljust(20), len(dd), round((pw / c).mean(), 1), round(FS.loc[dd, t].mean(), 2), round(FB.loc[dd, t].mean(), 2),
                  round(mm.abs().median(), 2), round(third, 2))
    P.to_pickle(D / "P.pkl"); Dd.to_pickle(D / "Dd.pkl")


if __name__ == "__main__":
    main()
