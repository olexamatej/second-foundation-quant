"""H1/H2 aggression variants on live days (read-only). Early days (01-05..02-12): research/sizing/live_replay.py inputs;
late days (03-15+): research/sizing/live_replay_late.py inputs. Fill/impact model identical to those scripts.
  nice -n 19 .venv/bin/python research/aggr/h1_live/run.py
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing"))
from evaluate import sizer  # noqa
from live_replay_late import live_shifts, fit  # noqa

KREAL, KDA = 0.0195, 0.0087
OUT = Path(__file__).parent
WHOLE = {f"agg{x}_1": x for x in (10, 20, 40, 60, 100)}
VAR = ["base", *WHOLE, "agg20_0.5", "agg40_0.5", "h16_19_40", "h16_23_40", "h16_19_40_v2rs", "h16_23_40_v2rs"]


def book(v, hour, s, d, L, n):
    if v.startswith("h16_"):
        hi_h = int(v.split("_")[1])
        if 16 <= hour <= hi_h:
            return sizer("agg40_1")(s, d, L, n, -500.0, 4000.0)
        return sizer("agg20_0.5" if v.endswith("v2rs") else "base")(s, d, L, n, -500.0, 4000.0)
    return sizer(v)(s, d, L, n, -500.0, 4000.0)


def load_rounds():
    R = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            R[r["day"]] = r
    return R


def inputs():
    """Yield (day, period, hour_row, s_hat_shifted, d_hat_v2rb, bias)."""
    rounds = load_rounds()
    P = pd.read_parquet(ROOT / "research/drift_fix/shat_v2r_live.parquet")
    lr = pd.read_parquet(ROOT / "research/drift_fix/live_replay.parquet")
    sb = lr[lr["variant"] == "v2rb"].groupby("day")[["shift", "bias"]].first()
    for d, r in sorted(rounds.items()):
        g = P[P["day"] == d].set_index("delivery_utc")
        if d not in sb.index or len(g) < 24 or len(r["hours"]) < 24:
            continue
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            t = pd.Timestamp(f"{d} {h['hour']}:00", tz="UTC")
            if t in g.index:
                yield d, "janfeb", h, t.hour, g.at[t, "s_hat"] + sb.loc[d, "shift"], g.at[t, "d_hat"], sb.loc[d, "bias"]
    sh_ = pd.read_json(ROOT / "runs/live/v2rb_shat.jsonl", lines=True)
    sh_["t"] = pd.to_datetime(sh_["delivery_utc"], utc=True)
    S = sh_.drop_duplicates("t", keep="last").set_index("t")["s_hat"]
    dh_ = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
    dh_["t"] = pd.to_datetime(dh_["delivery_utc"], utc=True)
    D = dh_.drop_duplicates("t", keep="last").set_index("t")["d_hat"]
    late = [d for d in rounds if d >= "2025-03-15"]
    LS = live_shifts(late)
    for d in sorted(late):
        H = pd.DataFrame(rounds[d]["hours"])
        H["t"] = pd.to_datetime(d + " " + H["hour"] + ":00", utc=True)
        H = H[H["t"].isin(S.index) & H["t"].isin(D.index) & H["realised"].notna() & H["da"].notna()]
        if len(H) < 20:
            continue
        s0, dh = S.loc[H["t"]].to_numpy(), D.loc[H["t"]].to_numpy()
        shift, bias, _, _ = fit(s0, dh, H["price"].to_numpy(), H["side"].to_numpy(), H["mw"].to_numpy(), [LS.get(d, 0.0)])
        for (_, h), s, ddh in zip(H.iterrows(), s0 + shift, dh):
            yield d, "mar_apr", h.to_dict(), int(h["t"].hour), s, ddh, bias


def main():
    rows, live = [], []
    for d, per, h, hour, s, dh, bias in inputs():
        sgl = 1.0 if h["side"] == "buy" else -1.0
        filled = h.get("filled") or 0.0
        own = filled * sgl
        real0, da0 = h["realised"] + KREAL * own, h["da"] - KDA * own
        live.append({"day": d, "hour": hour, "live_pnl": h["pnl"], "live_allfill": sgl * h["mw"] * (h["realised"] - h["da"]),
                     "live_filled": filled > 0})
        for base, b in (("v2rb", bias), ("no_dhat", 0.0)):
            for L in (20.0, 60.0, 180.0):
                n = 1 if L == 20.0 else 10
                for v in VAR:
                    ob = book(v, hour, s, dh + b, L, n)
                    ob = sorted(ob, key=lambda o: -o[1] if o[0] == "buy" else o[1])
                    net, qtot, sgn = 0.0, sum(o[2] for o in ob), 0.0
                    for side, lim, vol in ob:
                        sg = 1.0 if side == "buy" else -1.0
                        sgn = sg
                        dap = da0 + KDA * (net + sg * vol)
                        if (lim >= dap) if sg > 0 else (lim <= dap):
                            net += sg * vol
                        else:
                            break
                    dap = da0 + KDA * net
                    # all-fill counterfactual on the same side and q (what full fill would earn)
                    af = sgn * qtot * (real0 - KREAL * sgn * qtot - (da0 + KDA * sgn * qtot)) if qtot else 0.0
                    rows.append({"day": d, "period": per, "hour": hour, "base": base, "variant": v, "limit": L,
                                 "q": qtot, "net": net, "pnl": net * (real0 - KREAL * net - dap), "allfill": af})
    R = pd.DataFrame(rows)
    R.to_parquet(OUT / "hourly.parquet")
    pd.DataFrame(live).to_parquet(OUT / "live_hours.parquet")


if __name__ == "__main__":
    main()
