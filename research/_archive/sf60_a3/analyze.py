"""A3: does the spread relate to the DA price level/shape, D̂, or DA-curve slope? History (rec Ŝ/D̂, 2023-07..2024-12)
and live 2025 (dashboard market/range + VM v2rb_shat/v2rd_dhat copies in /tmp/a3). Read-only, no API key.

  uv run python -I research/sf60_a3/analyze.py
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
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

K0 = 0.02
LIVE = Path("/tmp/a3")


def hist() -> pd.DataFrame:
    rec = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "runs/research/sizing/rec_*.parquet")))])
    rec = rec.drop_duplicates("delivery_utc")
    arch = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(arch).set_index("delivery_utc")[["da", "realised", "spread"]]
    df = rec.set_index("delivery_utc").join(px, how="inner")
    cv = load_curves(arch)
    imp = {}
    for t in df.index:
        c = cv.get(t)
        if c is None:
            continue
        b, pb, _ = clear_book(*c, [("buy", 4000.0, 60.0)])
        _, ps, _ = clear_book(*c, [("sell", -500.0, 60.0)])
        imp[t] = (pb - b, b - ps)
    df["imp_buy"] = pd.Series({k: v[0] for k, v in imp.items()})
    df["imp_sell"] = pd.Series({k: v[1] for k, v in imp.items()})
    df["dh"] = df["d_hat"] + df["shift"]
    return df.reset_index()


def live() -> pd.DataFrame:
    rows = []
    for f in sorted(LIVE.glob("r_*.json")):
        for d in json.load(open(f))["days"]:
            for r in d["rows"]:
                if r.get("realised_available"):
                    rows.append((r["delivery_utc"], r["day_ahead_price_eur_mwh"], r["realised_price_eur_mwh"],
                                 r["spread_eur_mwh"], (r.get("team_result") or {}).get("net_energy_mwh", 0.0) or 0.0))
    m = pd.DataFrame(rows, columns=["delivery_utc", "da", "realised", "spread", "own"]).drop_duplicates("delivery_utc")
    m["delivery_utc"] = pd.to_datetime(m["delivery_utc"], utc=True)
    s = pd.read_json(LIVE / "v2rb_shat.jsonl", lines=True).drop_duplicates("delivery_utc", keep="last")
    d = pd.read_json(LIVE / "v2rd_dhat.jsonl", lines=True).drop_duplicates("delivery_utc", keep="last")
    for x in (s, d):
        x["delivery_utc"] = pd.to_datetime(x["delivery_utc"], utc=True)
    df = m.merge(s[["delivery_utc", "s_hat"]], on="delivery_utc").merge(d[["delivery_utc", "d_hat"]], on="delivery_utc")
    df["dh"] = df["d_hat"]
    return df


def feats(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("delivery_utc").copy()
    df["day"] = df["delivery_utc"].dt.strftime("%Y-%m-%d")
    df["h"] = df["delivery_utc"].dt.hour
    g = df.groupby("day")
    df["da_dev"] = df["da"] - g["da"].transform("mean")  # shape (not gate-legal: actual DA)
    df["dh_dev"] = df["dh"] - g["dh"].transform("mean")  # shape of D̂ (gate-legal)
    df["dh_lvl"] = g["dh"].transform("mean")
    df["dh_err"] = df["da"] - df["dh"]  # DA surprise (not gate-legal)
    df["pos"] = np.clip(df["s_hat"] / (2 * K0), -60, 60)
    return df


def corr_table(df: pd.DataFrame, label: str) -> list[str]:
    out = [f"### {label}: n={len(df)} h, {df.day.nunique()} d; corr(x, spread) hourly / daily-demeaned / t(β) on daily-cluster"]
    for x in ["da", "da_dev", "dh", "dh_dev", "dh_lvl", "dh_err", "s_hat", "imp_buy", "imp_sell"]:
        if x not in df or df[x].isna().all():
            continue
        v = df[[x, "spread"]].dropna()
        c = v[x].corr(v["spread"])
        # within-day correlation
        w = v.assign(day=df.loc[v.index, "day"]).groupby("day").transform(lambda s: s - s.mean())
        cw = w[x].corr(w["spread"])
        # daily-cluster t: per-day slope sign series
        dd = df.loc[v.index].groupby("day").apply(lambda q: np.corrcoef(q[x], q["spread"])[0, 1] if q[x].std() > 0 else np.nan).dropna()
        t = dd.mean() / dd.std() * np.sqrt(len(dd)) if len(dd) > 2 else np.nan
        out.append(f"| {x} | {c:+.3f} | {cw:+.3f} | within-day mean corr {dd.mean():+.3f} t {t:+.2f} |")
    # |spread| vs impact
    if "imp_buy" in df and df["imp_buy"].notna().any():
        v = df[["imp_buy", "imp_sell", "spread"]].dropna()
        out.append(f"| corr(imp_buy+imp_sell, |spread|) | {(v.imp_buy + v.imp_sell).corr(v.spread.abs()):+.3f} |")
    return out


def filt(df: pd.DataFrame, label: str) -> list[str]:
    """Proxy (no impact): pos·spread. Variants gate on D̂ relative to its trailing-free same-day/level quantiles."""
    out = [f"### {label} proxy filters, Δ vs base k€ total / daily t / drop-top5 k€"]
    base = (df.pos * df.spread).groupby(df.day).sum()
    q = df["dh_dev"]
    variants = {}
    for a in (0, 5, 10, 20):
        variants[f"buy only dh_dev<{a}, sell only dh_dev>-{a}"] = np.where(
            ((df.pos > 0) & (q < a)) | ((df.pos < 0) & (q > -a)), df.pos, 0.0)
        variants[f"buy only dh_dev>-{a}, sell only dh_dev<{a} (inverse)"] = np.where(
            ((df.pos > 0) & (q > -a)) | ((df.pos < 0) & (q < a)), df.pos, 0.0)
    lv = df["dh"]
    for X in (60, 80, 100, 120):
        variants[f"buy only dh<{X}"] = np.where((df.pos < 0) | (lv < X), df.pos, 0.0)
        variants[f"sell only dh>{X}"] = np.where((df.pos > 0) | (lv > X), df.pos, 0.0)
    for k in (0.1, 0.2, 0.4):
        variants[f"tilt pos += -{k}·dh_dev MW"] = np.clip(df.pos - k * q, -60, 60)
    out.append(f"| base | {base.sum()/1e3:+.0f} k€ |")
    for n, p in variants.items():
        v = (pd.Series(p, index=df.index) * df.spread).groupby(df.day).sum()
        dlt = v - base
        t = dlt.mean() / dlt.std() * np.sqrt(len(dlt)) if dlt.std() > 0 else 0
        dt5 = dlt.drop(v.nlargest(5).index).sum() if False else dlt.sort_values().iloc[:-5].sum()
        out.append(f"| {n} | {dlt.sum()/1e3:+.0f} | {t:+.2f} | {dt5/1e3:+.0f} |")
    return out


def main() -> None:
    H = feats(hist())
    L = feats(live())
    H.to_parquet("/tmp/a3/hist.parquet"); L.to_parquet("/tmp/a3/live.parquet")
    lines = []
    for lab, d in [("history 2023-07..2024-12", H), ("history 2023H2", H[H.day < "2024"]), ("history 2024", H[H.day >= "2024"]),
                   ("live 2025 all", L), ("live Jan-Jun", L[L.day < "2025-07"]), ("live Jul-Oct", L[L.day >= "2025-07"])]:
        lines += corr_table(d, lab) + [""]
    for lab, d in [("history", H), ("live 2025", L), ("live Jul-Oct", L[L.day >= "2025-07"])]:
        lines += filt(d, lab) + [""]
    txt = "\n".join(lines)
    print(txt)
    (ROOT / "research/sf60_a3/out.txt").write_text(txt)


if __name__ == "__main__":
    main()
