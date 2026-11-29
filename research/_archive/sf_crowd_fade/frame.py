"""Shared frame and frozen sf_r4_br candidate spec (research/sf_r4_br/cands.py), extended to the newest curves.

Inputs (rebuilt by this dir, not committed): out/shat_full.parquet (recompute.py) and out/hours.parquet (build_net.py).
Features, all gate-legal at D−1 12:00: s_final (Ŝ), net_l1 = decoded all-teams net of D−1 same hour, net_dm1 =
day-mean net of D−1 (the D−1 curve is released when D−1 settles, before the D gate; checked live: with round D open,
the D−1 curve is available and D is not), ry12 = mean spread D−1 00–11 (realised before the gate).
Ridge λ = 1 on unscaled features, intercept unpenalised, no hour FE: exactly cands.py.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
K, K0 = 0.029, 0.0195
END = "2026-04-28"  # frozen last delivery day (live Ŝ log diverges from the rebuild from 04-29, see README)
A0, B0, F0 = "2025-07-31", "2025-11-01", "2026-01-28"
FEATS = {"S+lag": ["s_final", "net_l1", "net_dm1", "ry12"], "lag": ["net_l1", "net_dm1", "ry12"], "S": ["s_final"]}


def load() -> pd.DataFrame:
    s = pd.read_parquet(HERE / "out/shat_full.parquet").dropna(subset=["spread"]).set_index("delivery_utc")
    cr = pd.read_parquet(HERE / "out/hours.parquet")
    cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
    net = cr.net
    s["net"] = net.reindex(s.index).to_numpy()
    s["net_l1"] = net.reindex(s.index - pd.Timedelta(days=1)).to_numpy()
    dm = net.groupby(net.index.floor("D")).mean()
    s["net_dm1"] = (s.index.floor("D") - pd.Timedelta(days=1)).map(dm)
    day = s.index.floor("D")
    m = s.index.hour < 12
    y12 = s.spread[m].groupby(s.index[m].floor("D")).mean()
    s["ry12"] = (day - pd.Timedelta(days=1)).map(y12)
    s = s[(s.index >= A0) & (s.index < pd.Timestamp(END, tz="UTC") + pd.Timedelta(days=1))]
    return s.dropna(subset=["net_l1", "net_dm1", "ry12", "spread"])


def X(g: pd.DataFrame, which: str) -> np.ndarray:
    return np.column_stack([np.ones(len(g))] + [g[c].to_numpy(float) for c in FEATS[which]])


def ridge(A: np.ndarray, y: np.ndarray, lam: float = 1.0) -> np.ndarray:
    return np.linalg.solve(A.T @ A + lam * np.diag(np.r_[0, np.ones(A.shape[1] - 1)]), A.T @ y)


def fit(train: pd.DataFrame, which: str) -> np.ndarray:
    tr = train.dropna(subset=["net"])
    return ridge(X(tr, which), tr.net.to_numpy())


def q(sh):
    return np.clip(np.asarray(sh, float) / (2 * K0), -60, 60)


def proxy(g: pd.DataFrame, sh, hours_off=()) -> pd.Series:
    qq = q(sh) * (~np.isin(g.index.hour, list(hours_off)))
    return pd.Series(qq * g.spread.to_numpy(), index=g.index).groupby(g.index.floor("D")).sum()


def stats(delta: pd.Series) -> dict:
    delta = delta.dropna()
    t = delta.mean() / delta.std() * np.sqrt(len(delta))  # as cands.py
    ex5 = delta.drop(delta.abs().nlargest(5).index).sum()
    return dict(n=len(delta), mean=delta.mean(), t=t, ex5=ex5, tot=delta.sum())


def fmt(st: dict) -> str:
    return f"n {st['n']:3d} Δ {st['mean']:+6.0f}/d t {st['t']:5.2f} ex5 {st['ex5']/1e3:+6.0f}k tot {st['tot']/1e3:+5.0f}k"
