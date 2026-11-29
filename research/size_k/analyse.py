"""Paired daily statistics for size_k (research/size_k/README.md). Reads out/*_hourly.parquet, writes out/analyse.txt.
Run: .venv/bin/python -I research/size_k/analyse.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
KS = ("0.035", "0.05", "0.1")
CAPS = ("60", "180")
KRS = ("0.0087", "0.02", "0.028")


def cell(H: pd.DataFrame, cap: str, k: str, kr: str) -> dict:
    d = H.assign(x=H[f"{cap}|{k}|{kr}"] - H[f"{cap}|0.0195|{kr}"]).groupby("day").x.sum()
    n = len(d)
    t = d.mean() / d.std(ddof=1) * np.sqrt(n) if n > 1 and d.std() > 0 else np.nan
    top = d.sort_values().iloc[:-5]
    mon = d.groupby(pd.to_datetime(d.index).strftime("%Y-%m")).sum()
    return dict(cap=cap, K=k, kr=kr, days=n, per_day=round(d.mean()), t=round(t, 2), total_k=round(d.sum() / 1e3, 1),
                ex5_per_day=round(top.mean()), ex5_total_k=round(top.sum() / 1e3, 1),
                months=f"{int((mon > 0).sum())}+/{int((mon < 0).sum())}-",
                base_per_day=round(H.groupby("day")[f"{cap}|0.0195|{kr}"].sum().mean()))


def table(H: pd.DataFrame, title: str) -> str:
    rows = [cell(H, c, k, kr) for c in CAPS for k in KS for kr in KRS]
    return f"## {title}\n" + pd.DataFrame(rows).to_string(index=False) + "\n"


def main() -> None:
    parts = []
    L = pd.read_parquet(OUT / "live_hourly.parquet")
    m = L[L.match]
    chk = (m["60|0.0195|net"] - m.net_own).abs()
    parts.append(f"live hours {len(L)}, matched {len(m)} ({len(m) / len(L):.1%}) on {m.day.nunique()} days; "
                 f"matched check: re-cleared base book net = actual net within 0.5 MW in {(chk <= 0.5).mean():.1%}\n")
    parts.append(table(m, "LIVE primary: matched hours (traded book stripped), Δ vs K=0.0195, €/day"))
    parts.append(table(L, "LIVE sensitivity: all hours (unmatched: actual net stripped as a market order)"))
    hp = OUT / "hist_hourly.parquet"
    if hp.exists():
        H = pd.read_parquet(hp)
        parts.append(f"history hours {len(H)} on {H.day.nunique()} days ({H.day.min()}..{H.day.max()})\n")
        parts.append(table(H, "HISTORY 2023-07..2024-12 (sign check only), Δ vs K=0.0195, €/day"))
    # bot/strategy.py dropped every order for delivery 00-05 UTC at 00:48 UTC 2026-11-29 (e43a749), so the live
    # book now trades 06-23 only; same tables on those hours (added after the pre-registration, sensitivity).
    day6 = lambda X: X[pd.to_datetime(X.t).dt.hour >= 6]  # noqa: E731
    parts.append(table(day6(m), "NIGHT-OFF book (06-23 UTC): LIVE matched hours"))
    if hp.exists():
        parts.append(table(day6(H), "NIGHT-OFF book (06-23 UTC): HISTORY"))
    txt = "\n".join(parts)
    (OUT / "analyse.txt").write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
