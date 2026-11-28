"""Out-of-sample v2 s_hat/d_hat per history row, daily refit at each day's gate (production bot/_v2_core.fitted).

  .venv/bin/python research/overlay/hist_shat.py   -> research/overlay/hist_shat.parquet
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1, _v2_core as core  # noqa: E402

LAM = 50.0
START = pd.Timestamp("2023-07-01", tz="UTC")


def main() -> None:
    a = core.training_arrays()
    t = pd.to_datetime(a["t"], utc=True)
    day = t.floor("D")
    s_hat = np.full(len(t), np.nan)
    d_hat = np.full(len(t), np.nan)
    for d in sorted(day[day >= START].unique()):
        cutoff = int((d - pd.Timedelta(hours=12)).value)
        m = core.fitted(cutoff, True, LAM)
        te = (day == d)
        cols = [a["I_names"].index(n) for n in m["I_names"]]
        I, F = a["I"][te][:, cols], a["F"][te]
        ss = m["c"][0] + sum(m["c"][k + 1] * v1.ridge_predict(mm, I) for k, mm in enumerate(m["imb"]))
        s_hat[te] = v1.ridge_predict(m["final"], np.column_stack([F, ss]))
        d_hat[te] = v1.ridge_predict(m["da"], F)
    out = pd.DataFrame({"delivery_utc": t, "spread": a["s"], "da": a["d"], "s_hat": s_hat, "d_hat": d_hat})
    out.to_parquet(Path(__file__).with_name("hist_shat.parquet"))
    print(out.dropna().describe())


if __name__ == "__main__":
    main()
