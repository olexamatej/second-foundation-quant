"""Trailing live-level correction of Ŝ, paired vs live config, history + live replay (see README pre-registration).

Usage: nice -n19 .venv/bin/python -I research/sf60_level/level.py /tmp/sflevel > research/sf60_level/out.txt
/tmp/sflevel holds r_*.json (dashboard live range) and v2rb_shat.jsonl (VM runs/live).
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sflevel")
KS = (0.0087, 0.02, 0.028)
K_REAL, CAP_MW, LCAP, MIN_DAYS = 0.0195, 60.0, 30.0, 5
GRID = [(src, hl, w) for src in ("resid", "raw") for hl in (3, 7, 14) for w in (0.5, 1.0)]


def ewma_level(daily: pd.Series, day: pd.Timestamp, hl: float) -> float:
    """EWMA of daily values over days ≤ D−2 (strictly before D−1)."""
    r = daily[daily.index <= day - pd.Timedelta(days=2)]
    r = r[r.index >= day - pd.Timedelta(days=120)]
    if len(r) < MIN_DAYS:
        return 0.0
    age = ((day - r.index) / pd.Timedelta(days=1)).to_numpy(float)
    w = 0.5 ** (age / hl)
    return float(np.clip(np.sum(w * r.to_numpy()) / np.sum(w), -LCAP, LCAP))


def pnl(s: np.ndarray, spread: np.ndarray, k: float) -> np.ndarray:
    q = np.sign(s) * np.minimum(CAP_MW, np.abs(s) / (2 * K_REAL))
    return q * spread - k * q * q


def evaluate(df: pd.DataFrame, name: str) -> list[dict]:
    """df: day (Timestamp), hour, s (live-config Ŝ), spread. Returns rows per config."""
    df = df.dropna(subset=["s", "spread"]).copy()
    g = df.groupby("day")
    good = g.size()
    daily = {"resid": (g.apply(lambda x: (x.spread - x.s).mean()))[good >= 20],
             "raw": g.spread.mean()[good >= 20]}
    days = sorted(df.day.unique())
    out = []
    for src, hl, w in GRID:
        L = pd.Series({d: ewma_level(daily[src], d, hl) for d in days})
        s2 = df.s.to_numpy() + w * df.day.map(L).to_numpy()
        row = {"set": name, "src": src, "hl": hl, "w": w, "L_mean": L.mean()}
        for k in KS:
            d = pd.Series(pnl(s2, df.spread.to_numpy(), k) - pnl(df.s.to_numpy(), df.spread.to_numpy(), k)).groupby(df.day.to_numpy()).sum()
            t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
            ex5 = d.sort_values().iloc[:-5].sum()
            mon = d.groupby(pd.DatetimeIndex(d.index).to_period("M")).sum()
            row.update({f"d_k{k}": d.sum() / 1e3, f"t_k{k}": t, f"ex5_k{k}": ex5 / 1e3,
                        f"mpos_k{k}": f"{(mon > 0).sum()}/{(mon < 0).sum()}"})
            if k == 0.02:
                row["months"] = " ".join(f"{p.strftime('%y%m')}:{v / 1e3:+.0f}" for p, v in mon.items())
        out.append(row)
    return out


def history() -> pd.DataFrame:
    d = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(str(ROOT / "research/hour_block/out/h_[abc].parquet")))])
    d = d[(d.variant == "base") & (d.mw == 60)]
    return pd.DataFrame({"day": pd.to_datetime(d.day, utc=True), "hour": d.hour, "s": d.s, "spread": d.spread})


def live() -> pd.DataFrame:
    sys.path.insert(0, str(ROOT))
    from bot import _v2rb_core as cb

    rows = []
    for f in sorted(SRC.glob("r_*.json")):
        for day in json.loads(f.read_text())["days"]:
            for r in day["rows"]:
                if r.get("realised_available") and r.get("spread_eur_mwh") is not None:
                    rows.append((pd.Timestamp(r["delivery_utc"]).tz_convert("UTC"), float(r["spread_eur_mwh"])))
    sp = pd.DataFrame(rows, columns=["delivery_utc", "spread"]).drop_duplicates("delivery_utc").sort_values("delivery_utc")
    st = {}
    for line in (SRC / "v2rb_shat.jsonl").read_text().splitlines():
        try:
            r = json.loads(line)
            st[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["s_hat"])
        except Exception:
            pass
    seed = cb._seed()
    shat = pd.concat([seed[~seed.index.isin(st.keys())], pd.Series(st)]).sort_index()
    sp["day"] = sp.delivery_utc.dt.floor("D")
    sp["hour"] = sp.delivery_utc.dt.hour
    sp["s_v2r"] = shat.reindex(pd.DatetimeIndex(sp.delivery_utc)).to_numpy()
    shifts = {}
    for d in sp.day.unique():
        v = cb.shift(sp[["delivery_utc", "spread"]], shat, d, 0.5, 10.0, 5, 15.0)
        shifts[d] = v or 0.0
    sp["s"] = sp.s_v2r + sp.day.map(shifts)
    return sp[["day", "hour", "s", "spread"]]


def main() -> None:
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    pd.set_option("display.max_colwidth", 200)
    h, lv = history(), live()
    print(f"history days {h.day.nunique()}  live days {lv.dropna().day.nunique()} ({lv.dropna().day.min():%F}..{lv.dropna().day.max():%F})")
    sets = [("hist", h), ("live_all", lv), ("live_60MW_0731+", lv[lv.day >= pd.Timestamp("2025-07-31", tz="UTC")]),
            ("live_pre0731", lv[lv.day < pd.Timestamp("2025-07-31", tz="UTC")])]
    res = []
    for name, df in sets:
        res += evaluate(df, name)
    r = pd.DataFrame(res)
    cols = ["set", "src", "hl", "w", "L_mean"] + [f"{a}_k{k}" for k in KS for a in ("d", "t", "ex5", "mpos")]
    print(r[cols].round(2).to_string(index=False))
    print()
    print(r[["set", "src", "hl", "w", "months"]].to_string(index=False))
    r.to_csv(Path(__file__).with_name("results.csv"), index=False)


if __name__ == "__main__":
    main()
