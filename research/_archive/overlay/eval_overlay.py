"""Previous-day realised overlay on v2: S' = S_v2 + w*m (variants below), history OOS and live.

Availability: at the gate for D (D-1 12:00 UTC) realised is known for D-1 hours 00..11 only.
Variants (m per delivery day D):
  add_p   : S + w*m_p,                 m_p = mean spread of D-1 hours 00..11
  shrink_p: S + w*(m_p - mean_D(S))    (pulls the day's mean prediction toward m_p)
  resid_p : S + w*(m_p - mean S_v2 on D-1 hours 00..11)
  add_full: S + w*m_full, m_full = mean of all D-1 hours  (LOOKAHEAD upper bound, not usable live)
PnL per hour = q*sgn*spread - K*q^2, q = min(L, |S'|/(2K)), price-taker at DA, full fill.

  nice -n 19 .venv/bin/python research/overlay/eval_overlay.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
K = 0.0195
WS = (0.0, 0.25, 0.5, 0.75, 1.0)
LIMITS = (20.0, 60.0, 180.0)
VARIANTS = ("add_p", "shrink_p", "resid_p", "add_full")


def day_inputs(df: pd.DataFrame) -> pd.DataFrame:
    """Per delivery day: m_p, m_full, mean S on D-1 hours 0..11 (all from D-1), day mean spread, prev day mean."""
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    d = df.assign(day=t.dt.floor("D"), h=t.dt.hour)
    am = d[d["h"] < 12].groupby("day").agg(m_p=("spread", "mean"), s_am=("s_hat", "mean"))
    full = d.groupby("day").agg(m_full=("spread", "mean"))
    per = am.join(full, how="outer")
    per.index = per.index + pd.Timedelta(days=1)  # D-1 info keyed by D
    out = full.rename(columns={"m_full": "day_mean"}).join(per, how="left")
    out["prev_mean"] = out["m_full"]
    return out


def overlay(df: pd.DataFrame, info: pd.DataFrame, variant: str, w: float) -> np.ndarray:
    day = df["delivery_utc"].dt.floor("D")
    i = info.reindex(day)
    s = df["s_hat"].to_numpy()
    m_p = i["m_p"].fillna(0.0).to_numpy()
    if variant == "add_p":
        adj = m_p
    elif variant == "shrink_p":
        adj = np.where(i["m_p"].notna(), m_p - df.groupby(day)["s_hat"].transform("mean").to_numpy(), 0.0)
    elif variant == "resid_p":
        adj = (i["m_p"] - i["s_am"]).fillna(0.0).to_numpy()
    else:
        adj = i["m_full"].fillna(0.0).to_numpy()
    return s + w * adj


def pnl(s_new: np.ndarray, spread: np.ndarray, limit: float) -> np.ndarray:
    q = np.minimum(limit, np.abs(s_new) / (2 * K))
    return q * np.sign(s_new) * spread - K * q * q


def table(df: pd.DataFrame, info: pd.DataFrame, limits, label: str) -> pd.DataFrame:
    day = df["delivery_utc"].dt.floor("D")
    dm = info["day_mean"].reindex(day).to_numpy()
    pm = info["prev_mean"].reindex(day).to_numpy()
    flip = np.isfinite(pm) & (np.sign(dm) != np.sign(pm))
    rows = []
    for v in VARIANTS:
        for w in WS:
            if w == 0 and v != "add_p":
                continue
            sn = overlay(df, info, v, w)
            hit = np.mean(np.sign(sn) == np.sign(df["spread"].to_numpy()))
            for L in limits:
                p = pd.Series(pnl(sn, df["spread"].to_numpy(), L)).groupby(day.to_numpy()).sum()
                fd = pd.Series(flip).groupby(day.to_numpy()).first()
                rows.append({"set": label, "L": int(L), "variant": "v2" if w == 0 else v, "w": w,
                             "total_k": p.sum() / 1e3, "worst_day_k": p.min() / 1e3,
                             "flip_k": p[fd.to_numpy()].sum() / 1e3, "n_flip": int(fd.sum()), "days": len(p),
                             "hit": round(hit, 3)})
    return pd.DataFrame(rows)


def live_frame(hist: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rows = {}
    for line in open(HERE / "pnl_snapshot.jsonl"):
        r = json.loads(line)
        rows[r["round"]] = r
    recs = []
    for r in rows.values():
        for h in r["hours"]:
            sgn = 1.0 if h["side"] == "buy" else -1.0
            clean = h["realised"] + sgn * K * (h["filled"] or 0.0)  # remove our own impact
            recs.append({"delivery_utc": pd.Timestamp(r["day"], tz="UTC") + pd.Timedelta(hours=int(h["hour"])),
                         "strategy": r["strategy"], "sgn": sgn, "mw": h["mw"], "price": h["price"], "da": h["da"],
                         "spread": clean - h["da"], "logged_pnl": h["pnl"]})
    lv = pd.DataFrame(recs)
    lv["delivery_utc"] = pd.to_datetime(lv["delivery_utc"], utc=True).astype("datetime64[ns, UTC]")
    lv = lv.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc")
    # Reconstruct S_v2 from the logged limit price: price = d_hat + sgn*(|S| - K*q); d_hat unknown -> DA.
    x = lv["sgn"] * (lv["price"] - lv["da"]) + K * lv["mw"]
    lv["s_price"] = lv["sgn"] * np.maximum(x, 2 * K * lv["mw"])
    lv["s_sign"] = lv["sgn"] * hist["s_hat"].abs().median()
    return lv, rows


def validate_proxy(hist: pd.DataFrame) -> dict:
    """How well the price-implied proxy recovers S_v2 on history (L=20, single order)."""
    h = hist.dropna()
    s, sgn = h["s_hat"].to_numpy(), np.sign(h["s_hat"].to_numpy())
    q = np.minimum(20.0, np.abs(s) / (2 * K))
    price = h["d_hat"].to_numpy() + sgn * (np.abs(s) - K * q)
    x = sgn * (price - h["da"].to_numpy()) + K * q
    prox = sgn * np.maximum(x, 2 * K * q)
    return {"corr_price_proxy": round(float(np.corrcoef(prox, s)[0, 1]), 3),
            "corr_sign_proxy": round(float(np.corrcoef(sgn, s)[0, 1]), 3),
            "median_abs_s": round(float(np.median(np.abs(s))), 2),
            "share_capped_at_20": round(float(np.mean(np.abs(s) >= 0.78)), 3)}


def main() -> None:
    hist = pd.read_parquet(HERE / "hist_shat.parquet")
    info = day_inputs(hist)  # D-1 info from all history (incl. pre-START rows)
    h = hist.dropna(subset=["s_hat"]).reset_index(drop=True)
    end = h["delivery_utc"].max().floor("D")
    out = []
    for label, n in (("hist_30d", 30), ("hist_90d", 90), ("hist_full", None)):
        sub = h if n is None else h[h["delivery_utc"] >= end - pd.Timedelta(days=n - 1)]
        out.append(table(sub.reset_index(drop=True), info, LIMITS, label))

    lv, _ = live_frame(hist)
    v2 = lv[lv["strategy"] == "v2"].copy()
    # live D-1 info: live logged hours, plus history for 2024-12-31
    for proxy in ("s_price", "s_sign"):
        lvp = v2.assign(s_hat=v2[proxy])
        b = pd.concat([hist[["delivery_utc", "spread", "s_hat"]],
                       lv[["delivery_utc", "spread"]].assign(s_hat=lv[proxy])]).drop_duplicates("delivery_utc", keep="last")
        li = day_inputs(b.sort_values("delivery_utc").reset_index(drop=True))
        for label, lo, hi in (("live_0105_0124", "2025-01-05", "2025-01-24"), ("live_0125+_OOS", "2025-01-25", "2099")):
            sub = lvp[(lvp["delivery_utc"] >= pd.Timestamp(lo, tz="UTC")) & (lvp["delivery_utc"] < pd.Timestamp(hi, tz="UTC") + pd.Timedelta(days=1))]
            t = table(sub.reset_index(drop=True), li, LIMITS, f"{label}[{proxy}]")
            out.append(t)
    res = pd.concat(out, ignore_index=True)
    res.to_csv(HERE / "results.csv", index=False)
    print("proxy validation:", validate_proxy(hist))
    print("live days:", v2["delivery_utc"].dt.floor("D").min(), v2["delivery_utc"].dt.floor("D").max())
    print("live logged v2 PnL k:", {
        "0105-0124": round(v2[v2["delivery_utc"] < pd.Timestamp("2025-01-25", tz="UTC")]["logged_pnl"].sum() / 1e3, 1),
        "0125+": round(v2[v2["delivery_utc"] >= pd.Timestamp("2025-01-25", tz="UTC")]["logged_pnl"].sum() / 1e3, 1)})
    pd.set_option("display.width", 250, "display.max_rows", 2000)
    print(res.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
