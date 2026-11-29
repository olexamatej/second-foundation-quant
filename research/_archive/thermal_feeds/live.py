"""Live test (2025-01..05) of the thermal / returning_outage / revision pieces on the cached live feeds. Read-only, no API.

Inputs (not committed): research/scripts/live_impact/cache/data_*.json (outlook, market, realised_fundamentals),
cache_feeds/{forecasts,notices}_<day>.json (live runs; notices incl. post-gate revisions — gate_inputs keeps the highest
version with published_utc <= gate), runs/live/pnl.jsonl (/tmp/sfx/snap copy: live DA, realised, our fills).
Per live day: brief from the outlook + feeds (notices of D-1 ∪ D = bot/run.py's D-1..D+1 window), then the live path
v2r.predict(physical_solar=True) -> Ŝ_v2r, solar adj; drift = _v2rb_core.shift over the rebuilt Ŝ_v2r store; baseline Ŝ =
Ŝ_v2r + drift + adj (= v2rb/v2rs). Pieces from _v2_core.fitted(t_end, extras=True) exactly as components.py.
Settlement as research/sizing/live_replay.py (own impact removed, DA += 0.0087·net, realised −= 0.028·net), 10 orders.

  .venv/bin/python research/thermal_feeds/live.py
"""
from __future__ import annotations

import glob, json, os, sys, tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research" / "sizing"))
os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_dhat.jsonl")[1]
os.environ["SF_V2RB_SHAT"] = tempfile.mkstemp(suffix="_shat.jsonl")[1]

from bot import _v1_core as v1, _v2_core as core, _v2rb_core as core_b, strategy_v2 as v2, strategy_v2r as v2r  # noqa
from bot import strategy_v2rb as v2rb  # noqa: E402
from evaluate import sizer  # noqa: E402

C = ROOT / "research/scripts/live_impact/cache"
CF = ROOT / "research/scripts/live_impact/cache_feeds"
OUT = ROOT / "research/thermal_feeds/out"
PNL = Path(os.environ.get("SF_PNL", "/tmp/sfx/snap/pnl.jsonl"))
KREAL, KDA = 0.028, 0.0087
FEAT = {"ro": "returning_outage_mw", "solar_rev": "solar_rev", "wind_rev": "wind_rev", "load_rev": "load_rev"}
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("tf_eval", ROOT / "research/thermal_feeds/evaluate.py")
_tf = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_tf)
variants, tstat = _tf.variants, _tf.tstat


def load_live():
    outlook, market, fund = {}, {}, {}
    for f in sorted(glob.glob(str(C / "data_*.json"))):
        d = json.loads(Path(f).read_text())
        for r in d.get("outlook", []):
            outlook[r["delivery_utc"]] = r
        for r in d.get("market", []):
            if r.get("realised_available") and r.get("settlement_price_eur_mwh") is not None:
                market[pd.Timestamp(r["delivery_start"])] = r
        for r in d.get("realised_fundamentals", []):
            if r.get("realised_available"):
                fund[pd.Timestamp(r["delivery_start"])] = r
    return outlook, market, fund


def main():
    outlook, market, fund = load_live()
    hist = v1.history_spreads()
    live_sp = pd.DataFrame([{"delivery_utc": t, "spread": r["settlement_price_eur_mwh"] - r["day_ahead_price_eur_mwh"],
                             "da": r["day_ahead_price_eur_mwh"]} for t, r in market.items()])
    sp = pd.concat([hist, live_sp], ignore_index=True).drop_duplicates("delivery_utc", keep="last") \
        .sort_values("delivery_utc", ignore_index=True)
    t_end = int(core.training_arrays()["t"].max()) + 1
    mod = core.fitted(t_end, True, v2.LAM)
    fb, fmu, fsd = mod["final"]
    b, c, names = fb[-1] / fsd[-1], mod["c"], mod["I_names"]
    days = sorted({p[:10] for p in outlook})
    rows = []
    for ds in days:
        D = pd.Timestamp(ds, tz="UTC")
        prods = [str(D + pd.Timedelta(hours=h)) for h in range(24)]
        fpath = CF / f"forecasts_{ds}.json"
        if not fpath.exists() or not all(p in outlook for p in prods):
            continue
        nt = {}
        for dd in (D - pd.Timedelta(days=1), D):
            p = CF / f"notices_{dd.date()}.json"
            if p.exists():
                for r in json.loads(p.read_text())["rows"]:
                    nt[(r["event_id"], r["version"])] = r
        brief = {"products": prods, "outlook": [outlook[p] for p in prods], "delivery_day": ds,
                 "simulated_gate_at": str(D - pd.Timedelta(hours=12)),
                 "_forecasts": json.loads(fpath.read_text())["rows"], "_notices": list(nt.values())}
        known = sp[sp["delivery_utc"] < D - pd.Timedelta(hours=12)]
        try:
            pred = v2r.predict(brief, known, physical_solar=True)
        except Exception as exc:
            print(ds, "predict failed", exc); continue
        if pred is None:
            print(ds, "no prediction"); continue
        day = v2.day_frame(brief, known)
        if not all(cc in day.columns and day[cc].notna().all() for cc in core.EXTRA_COLS):
            print(ds, "extras missing"); continue
        I = core.imbalance_features(core.with_da_view(day), list(core.EXTRA_COLS)).reindex(columns=names).to_numpy()
        e = np.column_stack([v1.ridge_predict(m, I) for m in mod["imb"]])
        core_b.record(pred["delivery_utc"], pred["s_hat"])
        drift = core_b.shift(known, core_b.store(), D, v2rb.K, v2rb.HALF_LIFE, v2rb.MIN_DAYS, v2rb.CAP) or 0.0
        g = pd.DataFrame({"delivery_utc": pd.to_datetime(prods, utc=True), "day": ds,
                          "s_v2r": pred["s_hat"].to_numpy(), "adj": pred["solar_adjustment"].to_numpy(), "drift": drift,
                          "d_hat": pred["d_hat"].to_numpy(), "p_thermal": b * c[4] * e[:, 3],
                          "returning_outage_mw": day["returning_outage_mw"].to_numpy(),
                          "thermal_announced": day["thermal_announced_mw"].to_numpy()})
        for key, col in FEAT.items():
            j = names.index(col)
            contrib = np.column_stack([m[0][j] * (I[:, j] - m[1][j]) / m[2][j] for m in mod["imb"]])
            g[f"p_{key}"] = b * contrib @ c[1:]
        rows.append(g)
    L = pd.concat(rows, ignore_index=True)
    L["s_base"] = L["s_v2r"] + L["drift"] + L["adj"]
    L["spread"] = [market[t]["settlement_price_eur_mwh"] - market[t]["day_ahead_price_eur_mwh"] if t in market else np.nan
                   for t in L["delivery_utc"]]
    L["thermal_gap"] = [fund[t]["thermal_available_mw"] if t in fund else np.nan for t in L["delivery_utc"]] - L["thermal_announced"]
    L.to_parquet(OUT / "live_components.parquet")
    # sanity: rebuilt Ŝ_v2r vs the bot's live record
    rec = pd.read_json("/tmp/sfx/snap/v2rb_shat.jsonl", lines=True)
    rec["delivery_utc"] = pd.to_datetime(rec["delivery_utc"], utc=True)
    m = L.merge(rec.drop_duplicates("delivery_utc", keep="last"), on="delivery_utc", suffixes=("", "_live"))
    print(f"live days {L['day'].nunique()} {L['day'].min()}..{L['day'].max()}; rebuilt vs live-recorded Ŝ_v2r: "
          f"n={len(m)} max|Δ|={np.abs(m['s_v2r'] - m['s_hat']).max():.3f}")
    S = L.dropna(subset=["spread"]).copy()
    S["resid"] = S["spread"] - S["s_base"]
    print("live predictive:")
    print(f"  thermal gap mean {S['thermal_gap'].mean():.0f} MW, corr(returning_outage, gap) {S['returning_outage_mw'].corr(S['thermal_gap']):.3f},"
          f" spread | ro>2GW {S.loc[S.returning_outage_mw > 2000, 'spread'].mean():.1f} (n={int((S.returning_outage_mw > 2000).sum())})"
          f" vs <=2GW {S.loc[S.returning_outage_mw <= 2000, 'spread'].mean():.1f}")
    for p in ("p_thermal", "p_ro", "p_solar_rev", "p_wind_rev", "p_load_rev"):
        x = S[p] - S[p].mean()
        print(f"  {p:12s} corr(spread) {S[p].corr(S['spread']):+.3f}  slope resid~piece {(x * (S.resid - S.resid.mean())).sum() / (x ** 2).sum():+.3f}")
    # settlement
    V = variants(S)
    fills = {}
    for line in PNL.read_text().splitlines():
        r = json.loads(line)
        if r.get("voided_by") is None:
            for h in r["hours"]:
                fills[pd.Timestamp(f"{r['day']} {h['hour']}:00", tz="UTC")] = h
    out = []
    for i, r in enumerate(S.itertuples(index=False)):
        h = fills.get(r.delivery_utc)
        if h is None or h.get("realised") is None or h.get("da") is None:
            continue
        own = (h["filled"] or 0.0) * (1.0 if h["side"] == "buy" else -1.0)
        real0, da0 = h["realised"] + 0.0195 * own, h["da"] - KDA * own
        for book, sz in (("v2rs", "agg20_0.5"), ("v2rb", "top0")):
            fn = sizer(sz)
            for Lmw in (60.0, 180.0):
                for k, dv in V.items():
                    ob = fn(r.s_base + dv[i], r.d_hat, Lmw, 10, -500.0, 4000.0, 0.0)
                    ob = sorted(ob, key=lambda o: -o[1] if o[0] == "buy" else o[1])
                    net = 0.0
                    for side, lim, vol in ob:
                        sg = 1.0 if side == "buy" else -1.0
                        if (lim >= da0 + KDA * (net + sg * vol)) if sg > 0 else (lim <= da0 + KDA * (net + sg * vol)):
                            net += sg * vol
                        else:
                            break
                    out.append((r.day, book, Lmw, k, net * (real0 - KREAL * net - (da0 + KDA * net))))
    R = pd.DataFrame(out, columns=["day", "book", "MW", "variant", "pnl"]).groupby(["book", "MW", "variant", "day"])["pnl"].sum()
    res = []
    for (book, Lmw, k), x in R.groupby(level=[0, 1, 2]):
        base = R.loc[(book, Lmw, "base")]
        dd = (x.droplevel([0, 1, 2]) - base).dropna()
        n_ho = int(round(len(dd) * 0.3))
        res.append({"book": book, "MW": Lmw, "variant": k, "days": len(dd), "base_eur_d": base.mean(), "delta_eur_d": dd.mean(),
                    "t": tstat(dd), "pct_pos": (dd > 0).mean(), "holdout30_delta": dd.iloc[-n_ho:].mean(), "holdout30_t": tstat(dd.iloc[-n_ho:])})
    res = pd.DataFrame(res)
    res.to_csv(OUT / "live_summary.csv", index=False)
    pd.set_option("display.width", 250)
    print(res.round(2).to_string())


if __name__ == "__main__":
    main()
