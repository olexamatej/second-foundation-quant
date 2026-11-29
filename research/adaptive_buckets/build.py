"""Build the shared hourly panel for adaptive_buckets -> data/adaptive_buckets/panel.parquet (read-only inputs).

  .venv/bin/python -I research/adaptive_buckets/build.py

One row per complete (day, h): day, h, era (hist/r1/r2/r3), cap, y, da, n, S_pre, S_log, z, shape14, dtype, is_hol, dow.
Sources and the S_pre reconstruction are documented in DATA.md next to this file.
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/adaptive_buckets"
ARCH = ROOT / "data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f/prices_hourly"
SHAT_LOG_START = "2026-06-29"  # first day in runs/live/shat_final.jsonl; dayside3_field `s` before it
K_REAL, JUMP_MU, JUMP_SD = 0.0195, 300.0, 2300.0
R2_START, R3_START = "2025-07-31", "2026-11-23"
CAP = {"r1": 20.0, "r2": 60.0, "r3": 180.0, "hist": 180.0}


# ---------- calendar (pure) ----------
def easter(y: int) -> dt.date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return dt.date(y, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def holidays(y: int) -> set[dt.date]:
    """CZ national public holidays ∪ DE nationwide holidays (same set as research/e180_calendar/cal.py)."""
    e = easter(y)
    cz = [(1, 1), (5, 1), (5, 8), (7, 5), (7, 6), (9, 28), (10, 28), (11, 17), (12, 24), (12, 25), (12, 26)]
    de = [(10, 3)]  # DE fixed dates not already in the CZ list (1-1, 5-1, 12-25, 12-26 shared)
    mov = [-2, 1, 39, 50]  # Good Friday, Easter Monday (CZ+DE); Ascension, Whit Monday (DE)
    return {dt.date(y, m, d) for m, d in cz + de} | {e + dt.timedelta(k) for k in mov}


def day_type(day: str) -> tuple[int, bool]:
    """(dtype, is_hol): 0 workday, 1 Saturday, 2 Sunday or holiday (a holiday on Saturday counts as 2)."""
    d = dt.date.fromisoformat(day)
    hol = d in holidays(d.year)
    return (2 if (d.weekday() == 6 or hol) else 1 if d.weekday() == 5 else 0), hol


# ---------- tilt features (pure) ----------
def shape14(y: pd.DataFrame, days: int = 14) -> pd.DataFrame:
    """Live hour_shape(): per day D, mean over days D-15..D-2 having >=20 settled h of (y_h - day mean); needs >=7 days.

    y: columns day, h, y (all available settled hours). Returns day, h, shape14 (NaN where too thin)."""
    P = y.pivot_table(index="day", columns="h", values="y", aggfunc="first")
    P.index = pd.to_datetime(P.index)
    P = P.reindex(pd.date_range(P.index.min(), P.index.max(), freq="D"))
    ok = P.notna().sum(axis=1) >= 20
    R = P.sub(P.mean(axis=1), axis=0).where(ok, axis=0)
    s = R.rolling(days, min_periods=1).sum().shift(2)  # window ending D-2
    c = R.notna().rolling(days, min_periods=1).sum().shift(2)
    nd = ok.astype(float).rolling(days, min_periods=1).sum().shift(2)
    M = (s / c.replace(0, np.nan)).where(nd >= max(5, days // 2), axis=0)
    out = M.stack(future_stack=True).rename("shape14").reset_index()
    out.columns = ["day", "h", "shape14"]
    out["day"] = out.day.dt.strftime("%Y-%m-%d")
    return out


def jump_z(w: pd.DataFrame) -> pd.Series:
    """Midnight wind jump z per day from provider-mean gate forecasts: (mean f(D,00) - f(D-1,23) - 300)/2300.

    w: columns day, h, wmean."""
    k = w.set_index(["day", "h"]).wmean
    days = sorted(w.day.unique())
    z = {}
    for d in days:
        prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
        a, b = k.get((d, 0)), k.get((prev, 23))
        z[d] = (a - b - JUMP_MU) / JUMP_SD if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
    return pd.Series(z, name="z")


def jump_weight(h):
    h = np.asarray(h)
    return np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))


# ---------- sources ----------
def live_hours() -> pd.DataFrame:
    H = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        d = json.load(open(f))
        for h in d["hours"]:
            H.append(dict(day=d["day"], h=int(h["hour_utc"]), cap=float(d["cap_mw"]), y=h.get("spread_eur_mwh"),
                          da=h.get("day_ahead_price_eur_mwh"), n=h.get("our_net_mwh") or 0.0))
    return pd.DataFrame(H).drop_duplicates(["day", "h"], keep="last")


def live_wind() -> pd.DataFrame:
    fs = sorted(glob.glob(str(ROOT / "data/opp180_jump/*.csv")))
    d = pd.concat([pd.read_csv(f, usecols=["delivery_utc", "forecasts.wind.forecasters_mw"]) for f in fs])
    t = pd.to_datetime(d.delivery_utc, utc=True)
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in d["forecasts.wind.forecasters_mw"]], float)
    w = pd.DataFrame(dict(day=t.dt.strftime("%Y-%m-%d"), h=t.dt.hour, wmean=W.mean(1)))
    return w.drop_duplicates(["day", "h"], keep="last")


def bot_out_tilts() -> dict[str, dict]:
    """Per delivery day, the 'hour shape:' and 'wind jump:' lines the live bot printed before that day's order line."""
    out, cur = {}, {}
    for line in open(ROOT / "runs/live/bot.out"):
        if line.startswith("hour shape:"):
            body = line.split(":", 1)[1].strip()
            cur["shape"] = {} if body == "off" else {int(a): float(b) for a, b in re.findall(r"(\d+):([+-]?\d+)", body)}
        elif line.startswith("wind jump:"):
            m = re.search(r"z=([+-]?[\d.]+)", line)
            cur["z"] = float(m.group(1)) if m else None
        else:
            m = re.search(r"day=(\d{4}-\d{2}-\d{2}) orders=", line)
            if m:
                out[m.group(1)] = cur
                cur = {}
    return out


def shat_log() -> pd.DataFrame:
    """Last logged row per day of runs/live/shat_final.jsonl, exploded to (day, h, S_log, strategy)."""
    rows = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(line)
        if r.get("aligned"):
            rows[r["day"]] = r
    X = []
    for d, r in rows.items():
        beta = re.search(r"-b([\d.]+)-", r["strategy"])
        for p, s in zip(r["products"], r["s_hat"]):
            t = pd.Timestamp(p).tz_convert("UTC")
            X.append(dict(day=t.strftime("%Y-%m-%d"), h=t.hour, S_log=float(s), strategy=r["strategy"],
                          beta=float(beta.group(1)) if beta else np.nan))
    return pd.DataFrame(X)


def pre_tilt(L: pd.DataFrame, P: pd.DataFrame, tilts: dict[str, dict]) -> pd.DataFrame:
    """S_pre = S_log - tilt_mw * 2K/β, tilt_mw = SHAPE*shape_h + JUMP*z*w(h) as active in that row's strategy.

    Flags from the strategy name (shape14xS, jumpJ, njumpN). Shape values: the bot's printed shape for that day when
    present, else our recomputed shape14 (same formula, same spreads), else 0 when the bot printed 'off'. z: the bot's
    printed z (None/'off' -> no jump). njump rows (night book = jump alone) are not in the local log; if present the
    night S_pre is set NaN."""
    L = L.merge(P[["day", "h", "shape14"]], on=["day", "h"], how="left")
    sh_mw = L.strategy.str.extract(r"-shape\d+x([\d.]+)")[0].astype(float).fillna(0.0)
    jp_mw = L.strategy.str.extract(r"-jump([\d.]+)")[0].astype(float).fillna(0.0)
    nj = L.strategy.str.contains(r"-njump")
    shp, zz, src = [], [], []
    for d, h, s14, smw in zip(L.day, L.h, L.shape14, sh_mw):
        t = tilts.get(d, {})
        if smw == 0:
            shp.append(0.0); src.append("none")
        elif "shape" in t:
            shp.append(float(t["shape"].get(h, 0.0)) if t["shape"] else 0.0); src.append("printed")
        else:
            shp.append(float(s14) if np.isfinite(s14) else 0.0); src.append("recomputed")
        zz.append(t.get("z") if t.get("z") is not None else np.nan)
    L["tilt_shape"], L["tilt_z"], L["tilt_src"] = shp, zz, src
    # printed shape is rounded to 1 EUR; on printed days use our exact recompute when it agrees within rounding
    exact = (L.tilt_src == "printed") & np.isfinite(L.shape14) & ((L.shape14 - L.tilt_shape).abs() <= 0.51)
    L.loc[exact, "tilt_shape"] = L.loc[exact, "shape14"]
    tilt_mw = sh_mw * L.tilt_shape + jp_mw * np.nan_to_num(L.tilt_z.to_numpy()) * jump_weight(L.h)
    L["S_pre"] = L.S_log - tilt_mw * 2 * K_REAL / L.beta.where(tilt_mw != 0, 1.0)
    L.loc[nj & (L.h < 6), "S_pre"] = np.nan
    L["shape_exact"] = exact
    return L.drop(columns=["shape14"])


def hist_panel() -> pd.DataFrame:
    X = []
    for f in sorted(glob.glob(str(ARCH / "*.parquet"))):
        x = pd.read_parquet(f)
        t = pd.to_datetime(x.delivery_utc, utc=True)
        X.append(pd.DataFrame(dict(day=t.dt.strftime("%Y-%m-%d"), h=t.dt.hour, y=x.spread_eur_mwh,
                                   da=x.day_ahead_price_eur_mwh,
                                   wmean=x[[f"wind_forecaster_{i}" for i in range(1, 5)]].mean(axis=1))))
    X = pd.concat(X, ignore_index=True).drop_duplicates(["day", "h"], keep="last")
    hs = pd.read_parquet(ROOT / "data/dayside2_size/hist.parquet")
    S = {(d, h): float(v) for d, arr in zip(hs.day, hs.S) for h, v in enumerate(arr)}
    X["S_pre"] = [S.get((d, h), np.nan) for d, h in zip(X.day, X.h)]
    X["S_log"] = X.S_pre
    X["z"] = X.day.map(jump_z(X))
    X = X.merge(shape14(X[["day", "h", "y"]]), on=["day", "h"], how="left")
    X["cap"], X["n"], X["era"] = 180.0, 0.0, "hist"
    return X.drop(columns=["wmean"])


def live_panel() -> tuple[pd.DataFrame, pd.DataFrame]:
    H = live_hours()
    H = H.merge(shape14(H[["day", "h", "y"]].dropna()), on=["day", "h"], how="left")
    H["z"] = H.day.map(jump_z(live_wind()))
    hp = pd.read_parquet(ROOT / "data/dayside3_field/hourly.parquet")
    s3 = pd.DataFrame(dict(day=hp.index.strftime("%Y-%m-%d"), h=hp.index.hour, S3=hp["s"].to_numpy()))
    L = pre_tilt(shat_log(), H, bot_out_tilts())
    H = H.merge(s3, on=["day", "h"], how="left").merge(L, on=["day", "h"], how="left")
    early = H.day < SHAT_LOG_START
    H.loc[early, "S_pre"] = H.loc[early, "S3"]
    H.loc[early, "S_log"] = H.loc[early, "S3"]
    # era by date: krejzac cap_mw says 20 for 2025-11-03..11-30, but our net reaches 60 MW there (mislabel)
    H["era"] = np.where(H.day < R2_START, "r1", np.where(H.day < R3_START, "r2", "r3"))
    H["cap"] = H.era.map(CAP)
    return H.drop(columns=["S3"]), L


def complete(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("day")
    ok = (g.y.apply(lambda s: s.notna().sum()) == 24) & (g.size() == 24) & \
         g.apply(lambda x: x[x.h >= 6].S_pre.notna().sum() == 18, include_groups=False)
    return df[df.day.isin(ok[ok].index)]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    H, L = live_panel()
    X = hist_panel()
    cols = ["day", "h", "era", "cap", "y", "da", "n", "S_pre", "S_log", "z", "shape14", "strategy", "tilt_src"]
    P = pd.concat([complete(X[X.day.between("2023-07-01", "2024-12-31")]), complete(H)], ignore_index=True)
    P = P.reindex(columns=cols)
    dtp = {d: day_type(d) for d in P.day.unique()}
    P["dtype"] = P.day.map(lambda d: dtp[d][0]).astype("int8")
    P["is_hol"] = P.day.map(lambda d: dtp[d][1])
    P["dow"] = pd.to_datetime(P.day).dt.day_of_week.astype("int8")
    P = P.sort_values(["day", "h"]).reset_index(drop=True)
    P.to_parquet(OUT / "panel.parquet", index=False)
    L.to_parquet(OUT / "shat_log_pretilt.parquet", index=False)
    for e, g in P.groupby("era", sort=False):
        print(f"{e:4s} {g.day.min()}..{g.day.max()} days {g.day.nunique():4d} z NaN days "
              f"{g.groupby('day').z.first().isna().sum():3d} shape NaN days {g.groupby('day').shape14.first().isna().sum():3d}")


if __name__ == "__main__":
    main()
