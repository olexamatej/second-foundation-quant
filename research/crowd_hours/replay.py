"""Live replay of the hourly "don't hurt yourself" cut at 60/180 MW on live 20 MW days with released curves. Read-only.

Per live hour: logged Ŝ (v2rb_shat), D̂ (v2rd_dhat), DA, realised, our fill (pnl.jsonl) and the others' net flow O
measured on the curves (flow.py). Our own impact is removed: DA0 = DA − KDA·own, RL0 = realised + kR·own.
Crowd world m: the others' flow is m·O → DA_m = DA0 + KDA·(m−1)·O, RL_m = RL0 − kR·(m−1)·O.
  m = 0 crowd gone (our F̂ is a stale phantom = worst case for the cut), m = 1 as measured, m = L/20 scales with the cap.
Book = v2rs (research/crowd180/bt.v2rs, 10 orders). Tranches fill most aggressive first, continuously, while the limit
clears DA_m + KDA·(our cumulative net). PnL = net·(RL_m − kR·net − DA_m − KDA·net).
F̂_h = EWMA (hl 7 d) of O over days ≤ D−2 (flow.forecasts), × m_hat (the scale we would measure: m for m ≥ 1, else 1).
Mixstars proxy (rival_proxy fit d): side = sign(ΣD−1 0–11 + ΣD−2 − 400 [spread sums at 20 MW scale]),
pos_h = clip(side + sign Ŝ_h)·L; only its change from our variant is counted (it is inside O already).

  uv run python -I research/crowd_hours/replay.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (HERE, ROOT, ROOT / "research/sizing", ROOT / "research/crowd180", ROOT / "research/crowd_sim"):
    sys.path.insert(0, str(p))

import flow as FL  # noqa: E402
from sim_hours import BETA, K0, KDA, our_book  # noqa: E402

NORD = 10


def fill(book: list, da: float) -> float:
    """Signed net filled MW against a linear DA response (slope KDA), most aggressive tranche first."""
    if not book:
        return 0.0
    buy = book[0][0] == "buy"
    net = 0.0
    for _, px, v in sorted(book, key=lambda x: -x[1] if buy else x[1]):
        room = ((px - da) / KDA - net) if buy else ((da - px) / KDA - net)
        x = float(np.clip(room, 0.0, v))
        net += x
        if x < v:
            break
    return net if buy else -net


def load_logs() -> pd.DataFrame:
    def jl(name, col):
        rows = [json.loads(x) for x in (HERE / f"cache/{name}.jsonl").read_text().splitlines()]
        s = pd.DataFrame(rows).drop_duplicates("delivery_utc", keep="last")
        return pd.Series(s[col].values, index=pd.to_datetime(s.delivery_utc, utc=True), name=col)
    return pd.concat([jl("v2rb_shat", "s_hat"), jl("v2rd_dhat", "d_hat")], axis=1)


def main() -> None:
    import sim_hours as SH
    tf = FL.load_tf()
    P = FL.panel(tf, "others")
    Fh = FL.forecasts(P, 2)["ew"]
    lg = load_logs()
    tf = tf.join(lg, how="inner").dropna(subset=["s_hat", "d_hat", "da_log", "realised", "others"])
    sp = (tf.realised - tf.da_log)
    ds = sp.groupby(tf.day).agg(am=lambda x: x[x.index.hour <= 11].sum(), full="sum")
    smix = np.sign(ds.am.shift(1) + ds.full.shift(2) - 400)
    rows = []
    for L in (60.0, 180.0):
        SH.L = L  # our_book reads the module-level cap
        for kR in (0.0, 0.0195):
            for m in (0.0, 1.0, L / 20):
                for name in ("base", "cutda", "cuthalf"):
                    for t, r in tf.iterrows():
                        own = r.own
                        da0, rl0 = r.da_log - KDA * own, r.realised + kR * own
                        ex = (m - 1) * r.others
                        da, rl = da0 + KDA * ex, rl0 - kR * ex
                        side = np.sign(r.s_hat)
                        mh = m if m >= 1 else 1.0
                        fh = Fh.at[r.day, r.hour] if r.day in Fh.index else np.nan
                        what = max(0.0, side * fh * mh) if np.isfinite(fh) else 0.0
                        bk = our_book(name, r.s_hat, r.d_hat, what)
                        net = fill(bk, da)
                        spr = rl - kR * net - (da + KDA * net)
                        sm = smix.get(r.day, 0.0)
                        pm = float(np.clip((sm if np.isfinite(sm) else 0.0) + side, -1, 1)) * L
                        rows.append(dict(L=L, kR=kR, m=m, v=name, day=r.day, hour=r.hour, net=net, us=net * spr,
                                         mix_delta=pm * (-(kR + KDA) * net), what=what))
    R = pd.DataFrame(rows)
    R.to_parquet(HERE / "out/replay.parquet")
    D = R.groupby(["L", "kR", "m", "v", "day"]).agg(us=("us", "sum"), mixd=("mix_delta", "sum")).reset_index()
    lines = [f"live replay: {D.day.nunique()} days {D.day.min()}..{D.day.max()} (Ŝ logged from 03-15, curves to 05-15)",
             "| L | kR | crowd m | base k/day | cutda Δ (t) | cuthalf Δ (t) | Δ(us−mix) cutda / cuthalf k/day |", "|---|---|---|---|---|---|---|"]
    for (L, kR, m), g in D.groupby(["L", "kR", "m"]):
        b = g[g.v == "base"].set_index("day")
        cells = []
        dd = []
        for v in ("cutda", "cuthalf"):
            x = g[g.v == v].set_index("day")
            d = (x.us - b.us)
            t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if d.std() > 0 else 0.0
            cells.append(f"{d.mean() / 1e3:+.2f} ({t:+.1f})")
            # gap vs Mixstars: our Δ minus Mixstars' Δ (Mixstars' change = mixd_v − mixd_base)
            dd.append(f"{(d - (x.mixd - b.mixd)).mean() / 1e3:+.2f}")
        lines.append(f"| {L:.0f} | {kR:g} | {m:g} | {b.us.mean() / 1e3:.1f} | {cells[0]} | {cells[1]} | {' / '.join(dd)} |")
    s = "\n".join(lines)
    (HERE / "out/replay.md").write_text(s)
    print(s)


if __name__ == "__main__":
    main()
