"""Capture-gap decomposition of live v2rs days (frozen snapshot /tmp/sfx/snap, read-only, no API).

Per hour h, with s = realised − DA, oracle = CAP·|s| (CAP = 20 MW live), pnl = sgn·s·filled:
  gap_h = oracle_h − pnl_h = (i) wrong side    CAP·|s|               if sgn·s < 0
                           + (iii) adverse fill filled·|s|           if sgn·s < 0  (filled on the wrong side)
                           + (ii) unfilled      (mw − filled)·|s|     if sgn·s ≥ 0  (limit too tight)
                           + (iv) size          (CAP − mw)·|s|        if sgn·s ≥ 0
The four parts add up to the gap exactly. "saved" = (mw − filled)·|s| on wrong-side hours (what tight limits avoided).
Grouped by UTC hour block and |Ŝ| bucket (Ŝ = /tmp/sfx/snap/v2rb_shat.jsonl, the live v2rb Ŝ incl. drift shift).

  .venv/bin/python research/capture_gap/decompose.py [--snap /tmp/sfx/snap]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CAP = 20.0
BLOCKS = [(0, 5, "00-05"), (6, 7, "06-07"), (8, 10, "08-10"), (11, 11, "11"), (12, 13, "12-13"), (14, 16, "14-16"),
          (17, 20, "17-20"), (21, 23, "21-23")]
SBINS, SLAB = [0, 5, 10, 20, 40, np.inf], ["<5", "5-10", "10-20", "20-40", ">=40"]


def block(h: int) -> str:
    return next(lab for a, b, lab in BLOCKS if a <= h <= b)


def load(snap: Path) -> pd.DataFrame:
    rounds = {}
    for line in (snap / "pnl.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["strategy"] == "v2rs" and r.get("voided_by") is None:
            rounds[r["day"]] = r
    rows = [dict(day=d, hour=int(h["hour"]), **{k: h[k] for k in ("side", "price", "mw", "filled", "da", "realised", "pnl")})
            for d, r in sorted(rounds.items()) for h in r["hours"] if h.get("realised") is not None]
    H = pd.DataFrame(rows)
    H["t"] = pd.to_datetime(H["day"] + " " + H["hour"].astype(str).str.zfill(2) + ":00", utc=True)
    S = pd.read_json(snap / "v2rb_shat.jsonl", lines=True)
    S["t"] = pd.to_datetime(S["delivery_utc"], utc=True)
    H = H.merge(S[["t", "s_hat"]], on="t", how="left")
    H["sgn"] = np.where(H["side"] == "buy", 1.0, -1.0)
    H["spread"] = H["realised"] - H["da"]
    return H


def decompose(H: pd.DataFrame) -> pd.DataFrame:
    a, right = H["spread"].abs(), H["sgn"] * H["spread"] >= 0
    f, mw = H["filled"].fillna(0.0), H["mw"]
    D = pd.DataFrame({"oracle": CAP * a, "pnl": H["sgn"] * H["spread"] * f})
    D["i_wrong_side"] = np.where(right, 0.0, CAP * a)
    D["ii_unfilled"] = np.where(right, (mw - f) * a, 0.0)
    D["iii_adverse_fill"] = np.where(right, 0.0, f * a)
    D["iv_size"] = np.where(right, (CAP - mw) * a, 0.0)
    D["saved_unfilled_wrong"] = np.where(right, 0.0, (mw - f) * a)
    D["gap"] = D["oracle"] - D["pnl"]
    # counterfactual: every order fully filled at the logged DA/realised (no extra impact)
    D["allfill_pnl"] = H["sgn"] * H["spread"] * mw
    D["n"] = 1
    D["right"] = right.astype(float)
    D["fill_frac"] = f / mw.where(mw > 0)
    D["fill_frac_right"] = np.where(right, D["fill_frac"], np.nan)
    D["fill_frac_wrong"] = np.where(right, np.nan, D["fill_frac"])
    D["block"] = H["hour"].map(block)
    D["sbin"] = pd.cut(H["s_hat"].abs(), SBINS, labels=SLAB, right=False)
    D["day"] = H["day"]
    return D


SUMS = ["oracle", "pnl", "gap", "i_wrong_side", "ii_unfilled", "iii_adverse_fill", "iv_size", "saved_unfilled_wrong",
        "allfill_pnl", "n"]
MEANS = ["right", "fill_frac", "fill_frac_right", "fill_frac_wrong"]


def table(D: pd.DataFrame, by: str | None) -> pd.DataFrame:
    g = D.groupby(by, observed=True) if by else D.assign(_all="all").groupby("_all")
    T = g[SUMS].sum().join(g[MEANS].mean())
    T["capture%"] = 100 * T["pnl"] / T["oracle"]
    for c in ("i_wrong_side", "ii_unfilled", "iii_adverse_fill", "iv_size"):
        T[c + "%gap"] = 100 * T[c] / T["gap"]
    return T


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snap", type=Path, default=Path("/tmp/sfx/snap"))
    a = ap.parse_args()
    H = load(a.snap)
    D = decompose(H)
    assert np.allclose(D[["i_wrong_side", "ii_unfilled", "iii_adverse_fill", "iv_size"]].sum(1), D["gap"])
    print(f"{D.day.nunique()} v2rs days {D.day.min()}..{D.day.max()}, {len(D)} hours, Ŝ missing {H.s_hat.isna().sum()}")
    print("check sum(pnl) vs logged:", round(D.pnl.sum()), round(H.pnl.sum()))
    out = {}
    for by in (None, "block", "sbin"):
        T = table(D, by)
        out[by or "all"] = T
        print(T.round(2).to_string(), "\n")
    sub = D[(D.day >= "2025-04-14") & (D.day <= "2025-05-02")]
    print("04-14..05-02:", table(sub, None).round(2).to_string())
    pd.concat(out, names=["group"]).round(3).to_csv(HERE / "decomp.csv")
    D.to_csv(HERE / "decomp_hours.csv", index=False)


if __name__ == "__main__":
    main()
