"""H3 live replay (data/engine = research/why_live/march_flip/live.py; base a_live = Ŝ_v2r + live shift)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / "research/why_live/march_flip"))

from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from research.drift_fix.live_replay import LIVE, all_spreads, gate_spreads, live_rounds  # noqa: E402
from variants import VARIANTS, shift  # noqa: E402
from h3var import plan, book  # noqa: E402

KREAL, KDA = 0.0195, 0.0087
from live import series  # noqa: E402  (march_flip/live.py)


def main() -> None:
    rounds = live_rounds()
    lh = pd.read_csv(LIVE); lh["t"] = pd.to_datetime(lh["delivery_start"], utc=True)
    sp = all_spreads(rounds, lh)
    seed = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    S = pd.concat([series(seed), series(pd.read_json(ROOT / "runs/live/v2rb_shat.jsonl", lines=True))])
    S = S[~S.index.duplicated(keep="last")].sort_index()
    D = pd.concat([series(seed, "d_hat"), series(pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True), "d_hat")])
    D = D[~D.index.duplicated(keep="last")]
    t_end = int(core.training_arrays()["t"].max()) + 1
    gam = {ex: core_r.fitted(t_end, ex, v2.LAM)["gamma"] for ex in (False, True)}
    rows = []
    for d, r in rounds.items():
        day = pd.Timestamp(d, tz="UTC")
        H = pd.DataFrame(r["hours"])
        if "realised" not in H or len(H) < 20:
            continue
        H["t"] = pd.to_datetime(d + " " + H["hour"] + ":00", utc=True)
        H = H[H["t"].isin(S.index) & H["t"].isin(D.index) & H["realised"].notna() & H["da"].notna()]
        gs = gate_spreads(sp, day)
        lag = core_r.lag1_features(gs, pd.Series([day]))["recent_y12"].iloc[0]
        if len(H) < 20 or not np.isfinite(lag):
            continue
        g = gam[day >= pd.Timestamp("2025-03-01", tz="UTC")]
        ov = float(g[0] + g[1] * lag)
        sh = shift(gs, S, day, *VARIANTS["a_live"][1:])
        sr = S.loc[H["t"]].to_numpy()
        s2 = sr - ov
        P, hd, dd = plan(s2, np.full(len(s2), ov), sh)
        dh_all = D.loc[H["t"]].to_numpy()
        for i, h in enumerate(H.itertuples()):
            own = (h.filled or 0.0) * (1.0 if h.side == "buy" else -1.0)
            real0, da0 = h.realised + KREAL * own, h.da - KDA * own
            for v, (sv, fv) in P.items():
                for kind in ("rb", "rs"):
                    for L in (60.0, 180.0):
                        net = 0.0
                        for side, lim, vol in book(kind, sv[i], dh_all[i], L, 10, fv[i]):
                            sg = 1.0 if side == "buy" else -1.0
                            dap = da0 + KDA * (net + sg * vol)
                            if (lim >= dap) if sg > 0 else (lim <= dap):
                                net += sg * vol
                            else:
                                break
                        rows.append({"variant": v, "book": kind, "day": d, "hour": h.t.hour, "mw": L, "net": net,
                                     "pnl": net * (real0 - KREAL * net - (da0 + KDA * net)),
                                     "spread": h.realised - h.da, "hd": bool(hd[i]), "dd": bool(dd),
                                     "s2": s2[i], "ov": ov, "live_pnl": r["pnl_eur"]})
    R = pd.DataFrame(rows)
    R.to_parquet(Path(__file__).parent / "out/live.parquet")
    print(R.day.nunique(), "days")


if __name__ == "__main__":
    main()
