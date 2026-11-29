"""(b)+(c) Walk-forward decomposition of v2's Ŝ into the thermal / revision pieces, and the ΔŜ of each re-weighting.

For every month M (2023-07..2024-12) _v2_core.fitted(cutoff = M start, extras=True) — rows < cutoff only — is applied to
M's hours. s_struct = c0 + Σ_k c_k·ê_k, ê_k = ridge_k(I). Ŝ_v2 depends on s_struct through the final ridge with slope
b = beta_final[s_struct]/sd. A re-weighting changes s_struct by Δs and Ŝ by b·Δs (lag-1 overlay and drift EWMA held fixed).

Pieces (EUR/MWh, already ×b, i.e. in Ŝ units):
  p_thermal      b·c_th·ê_th                       (whole thermal imbalance piece)
  p_ro           b·Σ_k c_k·contrib_k(returning_outage_mw)
  p_solar_rev / p_wind_rev / p_load_rev   same for each revision feature
Writes out/components.parquet (delivery_utc + pieces + spread + thermal gap).

  .venv/bin/python research/thermal_feeds/components.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import _v1_core as v1, _v2_core as core, strategy_v2 as v2  # noqa: E402

OUT = ROOT / "research" / "thermal_feeds" / "out"
FEAT = {"ro": "returning_outage_mw", "solar_rev": "solar_rev", "wind_rev": "wind_rev", "load_rev": "load_rev"}


def main():
    OUT.mkdir(exist_ok=True)
    a = core.training_arrays()
    h = core.history_frame()
    t = pd.DatetimeIndex(pd.to_datetime(a["t"], utc=True))
    parts = []
    for m0 in pd.date_range("2023-07-01", "2024-12-01", freq="MS", tz="UTC"):
        m1 = m0 + pd.offsets.MonthBegin(1)
        sel = (t >= m0) & (t < m1)
        mod = core.fitted(int(m0.value), True, v2.LAM)
        I = a["I"][sel]
        names = mod["I_names"]
        fb, fmu, fsd = mod["final"]
        b = fb[-1] / fsd[-1]
        c = mod["c"]
        e = np.column_stack([v1.ridge_predict(m, I) for m in mod["imb"]])  # solar, wind, load, thermal
        d = {"delivery_utc": t[sel], "p_thermal": b * c[4] * e[:, 3],
             "s_struct": c[0] + e @ c[1:], "b": b}
        for key, col in FEAT.items():
            j = names.index(col)
            contrib = np.column_stack([m[0][j] * (I[:, j] - m[1][j]) / m[2][j] for m in mod["imb"]])
            d[f"p_{key}"] = b * contrib @ c[1:]
        d["c_thermal"] = c[4]
        parts.append(pd.DataFrame(d))
        print(m0.date(), f"b={b:.3f} c_th={c[4]:.2f}", flush=True)
    out = pd.concat(parts, ignore_index=True)
    hh = h.loc[out["delivery_utc"]]
    out["spread"] = hh["spread_eur_mwh"].to_numpy()
    out["thermal_gap"] = (hh["thermal_available_mw"] - hh["thermal_announced_mw"]).to_numpy()
    out["returning_outage_mw"] = hh["returning_outage_mw"].to_numpy()
    out.to_parquet(OUT / "components.parquet")
    print(out.describe().T.round(2))


if __name__ == "__main__":
    main()
