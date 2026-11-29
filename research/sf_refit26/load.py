# vendored verbatim from a3689ec:research/_archive/sf_wind_gap/load.py (deleted in 6d5dfea)
"""Hourly panel from the krejzac mirror (data/krejzac/days/*.json) + live Ŝ log + gate wind features.
Driver/regime labels are realised: used only to LOCATE losses, never as a filter."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DAYS = ROOT / "data/krejzac/days"


def days_frame(start="2025-11-01"):
    H, D, T = [], [], []
    for f in sorted(DAYS.glob("*.json")):
        d = json.loads(f.read_text())
        if d["day"] < start or not d.get("complete"):
            continue
        b = d["benchmarks"]; ot = d["our_team"]
        pn = sorted(t["pnl_eur"] for t in d["teams"])
        med = float(np.median(pn))
        D.append(dict(day=d["day"], cap=d["cap_mw"], regime=d["regime"], us=ot["pnl_eur"], rank=ot["day_rank"],
                      med=med, full_buy=b["full_buy_eur"], oracle=b["oracle_eur"], n=len(pn)))
        for t in d["teams"]:
            T.append(dict(day=d["day"], team=t["team_name"], us=t["is_us"], pnl=t["pnl_eur"], rank=t["day_rank"],
                          mw=t.get("implied_avg_mw"), style=t.get("inferred_style"), ovr=t.get("overall_rank")))
        for h in d["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            H.append(dict(day=d["day"], t=pd.Timestamp(h["delivery_utc"]), h=h["hour_utc"], spread=h["spread_eur_mwh"],
                          net=h["our_net_mwh"], pnl=h["our_pnl_eur"], drv=h.get("dominant_driver"),
                          **{f"c_{k}": v for k, v in c.items()}))
    D = pd.DataFrame(D); H = pd.DataFrame(H); T = pd.DataFrame(T)
    # day-level driver = most frequent hourly driver label is what overview uses? take overview label instead
    ov = json.loads((ROOT / "data/krejzac/overview_all.json").read_text())
    lab = {r["day"]: r.get("dominant_driver") for r in ov["daily"]}
    D["driver"] = D["day"].map(lab)
    D["gap"] = D["us"] - D["med"]
    return D, H, T


def shat():
    rows = [json.loads(l) for l in open(ROOT / "runs/live/v2rb_shat.jsonl")]
    s = pd.DataFrame(rows); s["t"] = pd.to_datetime(s["delivery_utc"], utc=True)
    return s.drop_duplicates("t", keep="last").set_index("t")["s_hat"]


SECOND_WRITER_FROM = "2026-06-22"


def contaminated(H: pd.DataFrame) -> set:
    """Days >= 2026-06-22 whose settled book is not verifiably ours (second writer on the account, sf_mayjun 44b81e4):
    no pnl.jsonl row, revision != 1, > 180 orders, or any night (00-05 UTC) net in the krejzac hours (we trade no night)."""
    best = {}
    for l in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(l)
        if r.get("voided_by") is None and (r["day"] not in best or r["revision"] >= best[r["day"]]["revision"]):
            best[r["day"]] = r
    night = H[(H.h < 6) & (H.net.abs() > 0.5)].day.unique()
    bad = set()
    for d in sorted(H.day.unique()):
        if d < SECOND_WRITER_FROM:
            continue
        r = best.get(d)
        if r is None or r["revision"] != 1 or r["n_orders"] > 180 or d in night:
            bad.add(d)
    return bad
