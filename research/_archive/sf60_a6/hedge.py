"""A6: online expert weighting (Hedge on trailing proxy PnL, days <= D-2), paired vs live config.

Usage: nice -n19 .venv/bin/python -I research/sf60_a6/hedge.py /tmp/sfa6 > research/sf60_a6/out.txt
/tmp/sfa6: r_*.json (dashboard live range) + v2rb_shat.jsonl (VM runs/live, read-only copy).
Reuses sf60_level loaders (history = hour_block base Ŝ, live = logged Ŝ_v2r + v2rb shift) and its PnL proxy.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sfa6")
spec = importlib.util.spec_from_file_location("lvl", ROOT / "research/sf60_level/level.py")
lvl = importlib.util.module_from_spec(spec)
sys.argv = [sys.argv[0], str(SRC)]
spec.loader.exec_module(lvl)
lvl.SRC = SRC

CAP, KR, K = 60.0, 0.0195, 0.02
MIN_DAYS = 10


def q_of(s):
    return np.sign(s) * np.minimum(CAP, np.abs(s) / (2 * KR))


def hour_ewm(df: pd.DataFrame, hl: float | None) -> np.ndarray:
    """Per-hour trailing mean of realised spread over days <= D-2 (hl None = expanding)."""
    piv = df.pivot_table(index="day", columns="hour", values="spread")
    piv = piv.asfreq("D") if isinstance(piv.index, pd.DatetimeIndex) else piv
    m = piv.expanding(min_periods=MIN_DAYS).mean() if hl is None else piv.ewm(halflife=hl, min_periods=MIN_DAYS, ignore_na=True).mean()
    m = m.shift(2)  # value at D uses days <= D-2
    st = m.stack(future_stack=True).rename("v").reset_index()
    return df.merge(st, on=["day", "hour"], how="left").v.fillna(0).to_numpy()


def experts(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """Positions q (MW) per expert, aligned with df rows."""
    s = df.s.to_numpy()
    e = {"base": q_of(s), "half": 0.5 * q_of(s), "flat": np.zeros(len(df)),
         "buy": np.full(len(df), CAP), "sell": np.full(len(df), -CAP)}
    for name, hl in (("hr7", 7.0), ("hr30", 30.0), ("clim", None)):
        e[name] = q_of(hour_ewm(df, hl))
    return e


def pnl(q, spread):
    return q * spread - K * q * q


def hedge(df, E, eta, hl, gran, mix):
    """Weights per (day, block) from discounted trailing per-expert PnL over days <= D-2."""
    names = list(E)
    blk = (df.hour.to_numpy() // 6) if gran == "block" else np.zeros(len(df), int)
    sp = df.spread.to_numpy()
    P = pd.DataFrame({n: pnl(E[n], sp) for n in names})
    P["day"], P["blk"] = df.day.to_numpy(), blk
    G = P.groupby(["day", "blk"])[names].sum()  # daily per-block pnl per expert
    days = sorted(df.day.unique())
    W = {}
    for b in np.unique(blk):
        g = G.xs(b, level="blk").reindex(days)
        dec = 0.5 ** (1 / hl)
        acc, wsum = np.zeros(len(names)), 0.0
        hist = []
        for i, d in enumerate(days):
            # incorporate day i-2 into accumulators before deciding day i
            if i >= 2 and not g.iloc[i - 2].isna().all():
                v = g.iloc[i - 2].fillna(0).to_numpy()
                acc, wsum = acc * dec + v, wsum * dec + 1
                hist.append(v)
            if len(hist) < MIN_DAYS:
                w = np.eye(len(names))[0]
            else:
                sig = np.std(np.concatenate(hist[-60:])) + 1e-9
                score = acc / wsum / sig * np.sqrt(wsum)
                if eta == np.inf:
                    w = np.eye(len(names))[int(np.argmax(score))]
                else:
                    z = eta * (score - score.max())
                    w = np.exp(z) / np.exp(z).sum()
                w = mix * np.eye(len(names))[0] + (1 - mix) * w
            W[(d, b)] = w
    Wm = np.array([W[(d, b)] for d, b in zip(df.day.to_numpy(), blk)])
    Q = np.column_stack([E[n] for n in names])
    return (Wm * Q).sum(1), Wm, names


GRID = [(eta, hl, gran, mix) for gran in ("day", "block") for eta in (1.0, 3.0, np.inf) for hl in (10.0, 30.0) for mix in (0.0, 0.5)]


def stats(d):
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return d.sum() / 1e3, t, d.sort_values().iloc[:-5].sum() / 1e3


def run(name, df):
    df = df.dropna(subset=["s", "spread"]).sort_values(["day", "hour"]).reset_index(drop=True)
    E = experts(df)
    sp = df.spread.to_numpy()
    base = pnl(E["base"], sp)
    rows = []
    for n, q in E.items():
        d = pd.Series(pnl(q, sp)).groupby(df.day).sum()
        rows.append({"set": name, "cfg": f"expert:{n}", "tot_k": d.sum() / 1e3})
    print(pd.DataFrame(rows).round(0).to_string(index=False))
    out = []
    for eta, hl, gran, mix in GRID:
        q, Wm, names = hedge(df, E, eta, hl, gran, mix)
        d = pd.Series(pnl(q, sp) - base).groupby(df.day).sum()
        D, t, ex5 = stats(d)
        wbar = Wm.mean(0)
        mon = d.groupby(pd.DatetimeIndex(d.index).to_period("M")).sum()
        out.append({"set": name, "eta": eta, "hl": hl, "gran": gran, "mix": mix, "d_k": D, "t": t, "ex5_k": ex5,
                    "w_base": wbar[0], "top_other": names[1 + int(np.argmax(wbar[1:]))] + f"{wbar[1:].max():.2f}",
                    "months": " ".join(f"{p.strftime('%y%m')}:{v / 1e3:+.0f}" for p, v in mon.items())})
    return out


def main():
    pd.set_option("display.width", 300)
    pd.set_option("display.max_colwidth", 300)
    h, lv = lvl.history(), lvl.live()
    print(f"hist days {h.day.nunique()}  live days {lv.dropna().day.nunique()} ({lv.dropna().day.min():%F}..{lv.dropna().day.max():%F})")
    res = run("hist", h) + run("live", lv)
    r = pd.DataFrame(res)
    r.to_csv(Path(__file__).with_name("results.csv"), index=False)
    print(r.drop(columns="months").round(2).to_string(index=False))
    print(r[["set", "eta", "hl", "gran", "mix", "months"]].to_string(index=False))


if __name__ == "__main__":
    main()
