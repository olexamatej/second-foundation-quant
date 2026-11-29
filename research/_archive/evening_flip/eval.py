"""Evening (17–23 UTC) flip check: seasonal sign test + simple deployable variants.

History: research/spring_check/wf_v2rb_feeds.parquet (walk-forward live v2rb Ŝ, 2023–2024, hourly).
Live: pnl.jsonl (side, spread per hour). Live Ŝ store (runs/live/v2rb_shat.jsonl) ends 2025-04-16, so on live
Ŝ = side × PROXY (median |Ŝ| of evening hours in that store); live results are indicative only.
Simple PnL model at L MW: q = min(L, |Ŝ|/(2K)), pnl = q·(sign(Ŝ)·spread − K·q), K = 0.028 €/MWh per MW, full fill.
  .venv/bin/python research/evening_flip/eval.py [path/to/pnl.jsonl]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
K, L = 0.028, 180.0
EV = list(range(17, 24))


def load_hist() -> pd.DataFrame:
    d = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet")
    d = d[np.isfinite(d["s_hat"]) & np.isfinite(d["spread"])]
    return d[["day", "hour", "s_hat", "spread"]].reset_index(drop=True)


def load_live(path: Path) -> pd.DataFrame:
    by = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if not r.get("voided_by"):
            by[r["round"]] = r
    rounds = {r["day"]: r for r in sorted(by.values(), key=lambda x: (x["day"], x.get("submitted_utc", "")))}
    rows = [(d, int(h["hour"]), 1.0 if h["side"] == "buy" else -1.0, h["realised"] - h["da"], h["pnl"])
            for d, r in rounds.items() if r["strategy"].startswith("v2")
            for h in r["hours"] if h.get("realised") is not None and h.get("da") is not None]
    x = pd.DataFrame(rows, columns=["day", "hour", "side", "spread", "pnl_live"])
    st = [json.loads(s) for s in (ROOT / "runs/live/v2rb_shat.jsonl").read_text().splitlines() if s.strip()]
    st = pd.DataFrame(st)
    t = pd.to_datetime(st["delivery_utc"], utc=True)
    proxy = float(st.loc[t.dt.hour.isin(EV).to_numpy(), "s_hat"].abs().median())
    x["s_hat"] = x["side"] * proxy
    return x, proxy


def ewma_prev(daily: pd.Series, hl: float, lag: int, min_n: int = 3) -> pd.Series:
    """EWMA over days ≤ D−lag (gate D−1 12:00 knows evening spreads up to D−2)."""
    e = daily.ewm(halflife=hl, min_periods=min_n).mean()
    return e.shift(lag)


def variants(x: pd.DataFrame) -> dict[str, np.ndarray]:
    ev = x["hour"].isin(EV).to_numpy()
    s = x["s_hat"].to_numpy(float)
    days = sorted(x["day"].unique())
    E = x[ev]
    resid = (E["spread"] - E["s_hat"]).groupby(E["day"]).mean().reindex(days)
    sh_mean = E["s_hat"].groupby(E["day"]).mean().reindex(days)
    out = {"base": (s, 1.0), "a_skip": (s, np.where(ev, 0.0, 1.0)), "a_half": (s, np.where(ev, 0.5, 1.0))}
    for hl in (3, 5):
        sh = ewma_prev(resid.ffill(), hl, 2).fillna(0.0).clip(-30, 30)
        out[f"b_hl{hl}"] = (s + np.where(ev, x["day"].map(sh).to_numpy(float), 0.0), 1.0)
    for n in (7, 14):
        m = sh_mean.rolling(n, min_periods=3).mean().shift(1).fillna(0.0)  # Ŝ for D−1 is known at D's gate
        out[f"c_dm{n}"] = (s - np.where(ev, x["day"].map(m).to_numpy(float), 0.0), 1.0)
    return out


def pnl(s: np.ndarray, scale, spread: np.ndarray) -> np.ndarray:
    q = np.minimum(L, np.abs(s) / (2 * K)) * scale
    return q * (np.sign(s) * spread - K * q)


def table(x: pd.DataFrame, windows: dict[str, np.ndarray]) -> pd.DataFrame:
    V = variants(x)
    P = {v: pnl(s, sc, x["spread"].to_numpy(float)) for v, (s, sc) in V.items()}
    rows = []
    for w, m in windows.items():
        base_d = pd.Series(P["base"][m]).groupby(x["day"].to_numpy()[m]).sum()
        ev_m = m & x["hour"].isin(EV).to_numpy()
        for v in V:
            dd = pd.Series(P[v][m] - P["base"][m]).groupby(x["day"].to_numpy()[m]).sum()
            t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd)) if dd.std(ddof=1) > 0 else 0.0
            rows.append({"window": w, "days": len(dd), "variant": v, "base_k": base_d.sum() / 1e3,
                         "evening_k": P[v][ev_m].sum() / 1e3, "delta_k": dd.sum() / 1e3, "t": t,
                         "flip_pct": 100 * np.mean(np.sign(V[v][0][ev_m]) != np.sign(V["base"][0][ev_m]))})
    return pd.DataFrame(rows)


def seasonal(h: pd.DataFrame, lv: pd.DataFrame) -> str:
    out = []
    for name, x in (("hist", h), ("live", lv)):
        E = x[x["hour"].isin(EV)].copy()
        E["ym"] = E["day"].str[:7]
        dm = E.groupby("day").agg(sp=("spread", "mean"), sh=("s_hat", "mean"))
        dm["ym"] = dm.index.str[:7]
        g = dm.groupby("ym").agg(days=("sp", "size"), sp_mean=("sp", "mean"),
                                 t=("sp", lambda v: v.mean() / v.std(ddof=1) * np.sqrt(len(v))),
                                 pos_days=("sp", lambda v: (v > 0).mean()), shat_mean=("sh", "mean"))
        out.append(f"### {name}: evening 17–23 UTC daily-mean spread by month\n\n" + g.round(2).to_string())
        r = (dm["sp"] - dm["sh"])
        ac = {k: round(float(r.autocorr(k)), 3) for k in (1, 2, 3, 7)}
        out.append(f"{name} daily evening residual (spread − Ŝ) autocorr: {ac}")
        if name == "hist":
            H = x[x["hour"].isin(EV)].copy()
            H["m"] = H["day"].str[5:7].astype(int)
            hh = H[H["m"].isin([3, 4, 5])].groupby([H["day"].str[:4], "hour"])["spread"].mean().unstack().round(1)
            out.append("hist spring (MAM) evening mean spread by year × hour\n\n" + hh.to_string())
    return "\n\n".join(out)


def main() -> None:
    live_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs/live/pnl.jsonl"
    h = load_hist()
    lv, proxy = load_live(live_path)
    hd = h["day"].to_numpy()
    hw = {"hist all": np.ones(len(h), bool),
          "hist MAM 2023": (hd >= "2023-03-01") & (hd < "2023-06-01"),
          "hist MAM 2024": (hd >= "2024-03-01") & (hd < "2024-06-01"),
          "hist Apr15-May15 both": np.isin(pd.Series(hd).str[5:].between("04-15", "05-15"), True),
          "hist last 30 d": hd >= sorted(set(hd))[-30]}
    ld = lv["day"].to_numpy()
    lw = {"live all v2*": np.ones(len(lv), bool), "live < 04-14": ld < "2025-04-14",
          "live >= 04-14": ld >= "2025-04-14", "live last 30 d (hold-out)": ld >= sorted(set(ld))[-30]}
    T = pd.concat([table(h, hw), table(lv, lw)], ignore_index=True)
    OUT.mkdir(exist_ok=True)
    T.to_csv(OUT / "results.csv", index=False)
    md = ("```\n" + f"live Ŝ proxy |Ŝ| = {proxy:.2f}; live days {lv['day'].min()}..{lv['day'].max()}\n\n"
          + T.round(2).to_string(index=False) + "\n\n" + seasonal(h, lv) + "\n```\n")
    (OUT / "results.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
