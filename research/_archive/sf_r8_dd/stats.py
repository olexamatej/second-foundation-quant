"""Paired daily Δ stats: total, mean/day, t, ex-top-5 (drop the 5 best Δ days), months +/−."""
from __future__ import annotations

import numpy as np
import pandas as pd


def paired(base: pd.Series, alt: pd.Series) -> dict:
    d = (alt - base).dropna()
    n = len(d)
    t = d.mean() / (d.std(ddof=1) / np.sqrt(n)) if n > 2 and d.std() > 0 else np.nan
    ex5 = d.sort_values().iloc[:-5].sum() if n > 5 else np.nan
    idx = pd.to_datetime(d.index)
    mo = d.groupby(idx.strftime("%Y-%m")).sum()
    return dict(n=n, tot_k=d.sum() / 1e3, per_day=d.mean(), t=t, ex5_k=ex5 / 1e3,
                mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()))


def fmt(name: str, s: dict) -> str:
    return (f"| {name} | {s['n']} | {s['tot_k']:+.0f} | {s['per_day']:+.0f} | {s['t']:+.2f} | {s['ex5_k']:+.0f} | "
            f"{s['mpos']}/{s['mneg']} |")


HDR = "| variant | days | Δ k€ | Δ €/day | t | ex-top-5 k€ | months +/− |\n|---|---|---|---|---|---|---|"
