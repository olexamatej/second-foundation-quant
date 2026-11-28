"""Replay the live days (runs/live/pnl.jsonl, last row per round) under v2r vs v2. Read-only; no API.

Gate spreads for day D = history + live rows (pnl.jsonl per-hour realised − da, runs/live/diag + runs/diag_d
round data) whose product ended by D−1 12:00 (so D−1 00–11 only).

v2r = v2 + Δ, Δ = γ0 + γ1·recent_y12 (bot/_v2r_core, full-archive fit as live). v2's predicted realised is
recovered exactly from its live order: R̂ = price + sgn·K·mw (ladder, n=1). D̂ is only known on days whose live
brief + feeds were saved (runs/diag_d: exact replay); elsewhere D̂ ≈ DA + b (b = mean D̂ − DA on the exact days),
clipped so sign(R̂ − D̂) matches v2's live side. Then Ŝ_r = R̂ − D̂ + Δ, q_r = min(20, |Ŝ_r|/2K), limit
R̂ + Δ − sgn·K·q_r. Fill rule: buy fills iff limit ≥ DA, sell iff limit ≤ DA (live DA; unfilled = 0 PnL).
PnL = net·(realised₀ − K·net − DA), realised₀ = live realised + K·(v2's live net) (removes our own impact).
Variants: v2r (v2 limits rule), v2r_dadj (limit − b, D̂ bias-corrected), v2r_mkt (always filled).

  nice -n 19 .venv/bin/python research/lag1/live_replay.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import _v2r_core as core_r  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402

K = v2.K_REAL
OUT = ROOT / "research" / "lag1" / "out"


def live_rounds() -> dict[str, dict]:
    rows = {}
    for line in (ROOT / "runs/live/pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        rows[r["round"]] = r  # last row per round wins
    return {r["day"]: r for r in sorted(rows.values(), key=lambda r: r["day"])}


def live_spreads(rounds: dict[str, dict]) -> pd.DataFrame:
    out = []
    for f in [ROOT / "runs/live/diag/round_data_r0.json", *map(Path, sorted(glob.glob(str(ROOT / "runs/diag_d/round_data_*.json"))))]:
        for m in json.loads(f.read_text()).get("market", []):
            if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
                out.append((pd.Timestamp(m["delivery_start"]).tz_convert("UTC"),
                            m["settlement_price_eur_mwh"] - m["day_ahead_price_eur_mwh"]))
    for day, r in rounds.items():
        for h in r["hours"]:
            if h.get("realised") is not None and h.get("da") is not None:
                out.append((pd.Timestamp(f"{day} {h['hour']}:00", tz="UTC"), h["realised"] - h["da"]))
    s = pd.DataFrame(out, columns=["delivery_utc", "spread"])
    return s.drop_duplicates("delivery_utc", keep="first").sort_values("delivery_utc", ignore_index=True)


def gate_spreads(all_sp: pd.DataFrame, day: str) -> pd.DataFrame:
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    return all_sp[all_sp["delivery_utc"] + pd.Timedelta(hours=1) <= gate]


def exact_brief(day: str) -> dict | None:
    f = ROOT / f"runs/diag_d/brief_{day}.json"
    if not f.exists():
        return None
    b = json.loads(f.read_text())
    b["_forecasts"] = json.loads((ROOT / f"runs/diag_d/forecasts_{day}.json").read_text())["rows"]
    b["_notices"] = (json.loads((ROOT / f"runs/diag_d/notices_Dm1_{day}.json").read_text())["rows"]
                     + json.loads((ROOT / f"runs/diag_d/notices_D_{day}.json").read_text())["rows"])
    return b


def replay_day(day: str, r: dict, dhat: np.ndarray, delta: float, b: float) -> list[dict]:
    out = []
    for h, dh in zip(r["hours"], dhat):
        if h.get("realised") is None or h.get("da") is None:
            continue
        sg2 = 1.0 if h["side"] == "buy" else -1.0
        r_hat = h["price"] + sg2 * K * h["mw"]
        net2 = (h["filled"] or 0.0) * sg2
        real0 = h["realised"] + K * net2
        row = {"day": day, "hour": int(h["hour"]), "spread": h["realised"] - h["da"], "side_v2": h["side"],
               "pnl_v2_live": h["pnl"], "filled_v2_live": h["filled"] > 0}
        # v2 rule check (should reproduce live fills/PnL)
        f2 = (h["price"] >= h["da"]) if sg2 > 0 else (h["price"] <= h["da"])
        row["filled_v2_rule"] = bool(f2)
        row["pnl_v2"] = (h["mw"] * sg2 * (real0 - K * h["mw"] * sg2 - h["da"])) if f2 else 0.0
        s_r = r_hat - dh + delta
        sgr = 1.0 if s_r > 0 else -1.0
        q = min(20.0, abs(s_r) / (2 * K))
        row["side_r"] = "buy" if sgr > 0 else "sell"
        for name, lim in (("v2r", r_hat + delta - sgr * K * q), ("v2r_dadj", r_hat + delta - b - sgr * K * q),
                          ("v2r_mkt", None)):
            f = True if lim is None else ((lim >= h["da"]) if sgr > 0 else (lim <= h["da"]))
            net = q * sgr if f else 0.0
            row[f"pnl_{name}"] = net * (real0 - K * net - h["da"])
            row[f"filled_{name}"] = bool(f)
        out.append(row)
    return out


def main() -> None:
    rounds = live_rounds()
    all_sp = pd.concat([v1.history_spreads(), live_spreads(rounds)], ignore_index=True)
    all_sp = all_sp.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    t_end = int(core.training_arrays()["t"].max()) + 1
    model = core_r.fitted(t_end, True, v2.LAM)
    print("gamma (full archive):", np.round(model["gamma"], 4))
    exact, checks = {}, []
    for day in rounds:
        b = exact_brief(day)
        if b is None:
            continue
        sp = gate_spreads(all_sp, day)
        p2, pr = v2.predict(b, sp), v2r.predict(b, sp)
        hrs = [int(h["hour"]) for h in rounds[day]["hours"]]
        live_side = np.array([1 if h["side"] == "buy" else -1 for h in rounds[day]["hours"]])
        exact[day] = p2["d_hat"].to_numpy()[hrs]
        da = np.array([h["da"] for h in rounds[day]["hours"]])
        rh = np.array([h["price"] + s * K * h["mw"] for h, s in zip(rounds[day]["hours"], live_side)])
        checks.append({"day": day, "v2_side_match": float((np.sign(p2["s_hat"].to_numpy()[hrs]) == live_side).mean()),
                       "R_hat_err": float(np.abs(rh - (p2["s_hat"] + p2["d_hat"]).to_numpy()[hrs]).mean()),
                       "dhat_minus_da": float((exact[day] - da).mean()),
                       "delta_r": float((pr["s_hat"] - pr["s_v2"]).mean()) if pr is not None else np.nan})
    ck = pd.DataFrame(checks)
    b = float(ck["dhat_minus_da"].mean()) if len(ck) else 0.0
    rows = []
    for day, r in rounds.items():
        if r.get("strategy") != "v2" or len(r["hours"]) < 24:
            continue
        sp = gate_spreads(all_sp, day)
        y12 = core_r.lag1_features(sp, pd.Series([pd.Timestamp(day, tz="UTC")]))["recent_y12"].iloc[0]
        delta = float(core_r.overlay(model, np.array([[y12]]))[0]) if np.isfinite(y12) else 0.0
        if day in exact:
            dh = exact[day]
        else:
            dh = []
            for h in r["hours"]:
                sg = 1.0 if h["side"] == "buy" else -1.0
                r_hat = h["price"] + sg * K * h["mw"]
                d = h["da"] + b
                dh.append(min(d, r_hat - 0.05) if sg > 0 else max(d, r_hat + 0.05))
            dh = np.array(dh)
        for x in replay_day(day, r, dh, delta, b):
            rows.append(x | {"exact": day in exact, "y12": y12, "delta": delta})
    d = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    d.to_parquet(OUT / "live_replay.parquet")
    pd.set_option("display.width", 220)
    print(ck.round(2).to_string(index=False))
    print(f"b = mean(D̂ − DA) on exact days = {b:.2f}")
    print("v2 fill rule vs live fills agreement:", round((d["filled_v2_rule"] == d["filled_v2_live"]).mean(), 3))
    t = d.groupby("day").agg(exact=("exact", "first"), y12=("y12", "first"), delta=("delta", "first"),
                             mean_spread=("spread", "mean"),
                             buys_v2=("side_v2", lambda x: (x == "buy").sum()), buys_r=("side_r", lambda x: (x == "buy").sum()),
                             v2_live=("pnl_v2_live", "sum"), v2_rule=("pnl_v2", "sum"), v2r=("pnl_v2r", "sum"),
                             v2r_dadj=("pnl_v2r_dadj", "sum"), v2r_mkt=("pnl_v2r_mkt", "sum"))
    t = t[t.index >= "2025-01-20"]
    print(t.round(1).to_string())
    for lo, hi in (("2025-01-20", "2025-01-24"), ("2025-01-25", "2099")):
        x = t[(t.index >= lo) & (t.index <= hi)]
        print(lo, hi, x[["v2_live", "v2_rule", "v2r", "v2r_dadj", "v2r_mkt"]].sum().round(0).to_dict())


if __name__ == "__main__":
    main()
