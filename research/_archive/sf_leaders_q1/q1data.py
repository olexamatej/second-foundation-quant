"""Shared inputs for sf_leaders_q1 (read-only, GET caches only).

- hourly live spreads + DA (/tmp/sfrefit via sf60_refit2/livedata)
- live ON Ŝ (frozen bot on rebuilt briefs: /tmp/sfrefit2/r3_arms.parquet + atlas_arms_ext.parquet + q1_arms.parquet),
  with the v2rb drift shift and thermal term exactly as sf_r3/eval.py
- gate-known hourly features from the briefs (forecast blends per provider, DA, lagged spreads)
- team PnL: /tmp/sfm/teams.json (delivery days to 10-29, all teams), runs/live/leaderboard.jsonl (top-5+us blocks),
  data/leaderboard_snaps/snaps.jsonl + data/sf_leaders_q1/snaps.jsonl (all teams, noon windows d 12:00..d+1 11:00)
"""
import json, sys
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
import livedata as ld  # noqa: E402

US = "bahnaci.cz"
LEAD = {"gex": "gex", "Els Quantre Fantàstics": "Els", "Gaians": "Gaians", "aLLMighty aLLMonds": "aLLMonds",
        "fritezovane opice": "opice"}


@lru_cache(1)
def spreads():
    L = ld.live_spreads().set_index("delivery_utc")
    return L


@lru_cache(1)
def shat():
    """Live ON Ŝ' = Ŝ_v2r + drift(own history) + thermal, as sf_r3/eval.py (proxy sizing off this)."""
    from bot import _v2rb_core as cb
    fs = ["/tmp/sfrefit2/r3_arms.parquet", "/tmp/sfrefit2/atlas_arms_ext.parquet", "/tmp/sfrefit2/q1_arms.parquet"]
    X = pd.concat([pd.read_parquet(f) for f in fs if Path(f).exists()])
    X = X[~X.index.duplicated(keep="last")].sort_index()
    sp = spreads().spread.rename("spread").rename_axis("delivery_utc").reset_index()
    S = X.on
    sh = {d: (cb.shift(sp, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in sorted(S.index.floor("D").unique())}
    return (S + S.index.floor("D").map(sh).to_numpy() + X.th).rename("shat"), X


def proxy_q(s, cap=60.0):
    return np.sign(s) * np.minimum(cap, np.abs(s) / 0.039)


@lru_cache(1)
def features():
    """Per delivery hour, gate-known (D-1 12:00) features."""
    out, mk, _ = ld.round_data()
    rows = []
    for k, r in out.items():
        t = pd.Timestamp(k, tz="UTC")
        d = {"t": t}
        for tech in ("load", "wind", "solar"):
            v = [r.get(f"{tech}_forecaster_{i}") for i in range(1, 5)]
            for i, x in enumerate(v, 1): d[f"{tech}{i}"] = x
            d[tech] = np.nanmean([x for x in v if x is not None]) if any(x is not None for x in v) else np.nan
        d["thermal"] = r.get("thermal_announced_mw")
        m = mk.get(t)
        d["da"] = m.get("day_ahead_price_eur_mwh") if m else np.nan
        rows.append(d)
    F = pd.DataFrame(rows).set_index("t").sort_index()
    F["netload"] = F.load - F.wind - F.solar
    F["disp_load"] = F[[f"load{i}" for i in range(1, 5)]].std(axis=1)
    F["disp_wind"] = F[[f"wind{i}" for i in range(1, 5)]].std(axis=1)
    sp = spreads().spread
    day = F.index.floor("D")
    # lagged spreads: am1 = mean spread D-1 00..11 (known at gate), d2 = mean spread of D-2, same hour D-2
    dm = sp.groupby(sp.index.floor("D")).mean()
    am = sp[sp.index.hour <= 11]; am1 = am.groupby(am.index.floor("D")).mean()
    F["am1"] = am1.reindex(day - pd.Timedelta(days=1)).to_numpy()
    F["d2"] = dm.reindex(day - pd.Timedelta(days=2)).to_numpy()
    F["sh2"] = sp.reindex(F.index - pd.Timedelta(days=2)).to_numpy()
    F["da_dev"] = F.da - F.groupby(day).da.transform("mean")
    F["da_lvl"] = F.groupby(day).da.transform("mean")
    F["dow"] = F.index.dayofweek; F["hour"] = F.index.hour
    for c in ("netload", "load", "wind", "solar", "da_lvl"):
        dmn = F.groupby(day)[c].transform("mean")
        F[c + "_z"] = dmn - dmn.rolling(24 * 14, min_periods=24 * 5).mean()  # day level vs trailing 2 w
    return F


def window_key(idx, noon):
    """Delivery-day key or noon window key (hours d 12:00..d+1 11:00 -> d)."""
    i = idx - pd.Timedelta(hours=12) if noon else idx
    return i.floor("D").strftime("%Y-%m-%d")


@lru_cache(1)
def teams_daily():
    T = json.load(open("/tmp/sfm/teams.json"))
    id2 = {t["team_id"]: t["team_name"] for t in T["teams"]}
    rows = [(d["day"], id2.get(k, k), v) for d in T["daily"] if d.get("complete") for k, v in d["published_pnl_eur"].items()]
    return pd.DataFrame(rows, columns=["day", "team", "pnl"]).pivot(index="day", columns="team", values="pnl")


def _snaps(p):
    if not p.exists(): return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


@lru_cache(1)
def snaps_daily():
    """Noon-window daily PnL for all teams from poller snapshots (consecutive as_of days only)."""
    rows = []
    for p in (ROOT / "data/leaderboard_snaps/snaps.jsonl", ROOT / "data/sf_leaders_q1/snaps.jsonl"):
        X = _snaps(p)
        for a, b in zip(X, X[1:]):
            da, db = pd.Timestamp(a["as_of_simulated_at"]).date(), pd.Timestamp(b["as_of_simulated_at"]).date()
            if (db - da).days != 1: continue
            for t, v in b["teams"].items():
                if t in a["teams"]: rows.append((str(da), t, v - a["teams"][t]))
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows, columns=["day", "team", "pnl"]).drop_duplicates(["day", "team"]).pivot(index="day", columns="team", values="pnl")


@lru_cache(1)
def cum_points():
    """Cumulative PnL checkpoints {noon-window-end key: {team: cum}}; key d = last window included starts d-1."""
    cum = {}
    for l in open(ROOT / "runs/live/leaderboard.jsonl"):
        j = json.loads(l); d = str(pd.Timestamp(j["as_of"]).date())
        cum.setdefault(d, {}).update({t[1]: t[2] for t in j.get("top5", [])} | {US: j["pnl_eur"]})
    for p in (ROOT / "data/leaderboard_snaps/snaps.jsonl", ROOT / "data/sf_leaders_q1/snaps.jsonl"):
        for j in _snaps(p): cum.setdefault(str(pd.Timestamp(j["as_of_simulated_at"]).date()), {}).update(j["teams"])
    return dict(sorted(cum.items()))


def blocks(start="2025-11-01"):
    """Blocks between consecutive checkpoints as_of a -> b: noon windows a .. b-1 (keys). Team PnL = diff if present at both."""
    C = cum_points(); keys = [k for k in C if k >= start]
    out = []
    for a, b in zip(keys, keys[1:]):
        wins = [str(x.date()) for x in pd.date_range(a, pd.Timestamp(b) - pd.Timedelta(days=1))]
        r = {"a": a, "b": b, "wins": wins}
        for t in set(C[a]) & set(C[b]): r[t] = C[b][t] - C[a][t]
        out.append(r)
    return out
