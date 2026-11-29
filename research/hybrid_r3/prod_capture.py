"""Replay production v2rs over the R2 official days, gate by gate, recording every intermediate piece.

Run on the VM from a temp copy of bot/ (see README). Usage:
  python prod_replay.py <data_root> <out_parquet> <extras:1|0>
data_root has market_index/r2-official-20260828 and market_index/grid-r2-feeds-20260828 (or grid-feeds) and history/.
"""
from __future__ import annotations
import gzip, json, sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import numpy as np, pandas as pd

import pickle
inputs, out_path, extras = Path(sys.argv[1]), sys.argv[2], True
official, feeds = inputs / "official", inputs / "feeds"

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2rb_core, strategy_v2rd, strategy_v2rb, strategy_v2rs
from bot import strategy_v2 as v2

man = json.loads((official / "manifest.json").read_bytes())
days = pd.date_range(man["start"], man["stop"], inclusive="left", tz="UTC")

# ---- build briefs and the settled tape (same as sf_harness round2_official) ----
briefs, tape_parts, ends_all = [], [], []
for day in days:
    d = json.loads(gzip.decompress((official / f"{day.date()}.json.gz").read_bytes()))
    raw = d["brief"]
    products = pd.DatetimeIndex(pd.to_datetime(raw["products"], utc=True))
    mk = {pd.Timestamp(r["delivery_start"]): r for r in d["market"]}
    ol = {pd.Timestamp(r["delivery_utc"]): r for r in raw["outlook"]}
    brief = {"delivery_day": raw["delivery_day"], "products": list(products.to_pydatetime()),
             "simulated_gate_at": raw["simulated_gate_at"], "outlook": [ol[t] for t in products],
             "order_constraints": raw["order_constraints"]}
    briefs.append(brief)
    tape_parts.append(pd.DataFrame({"delivery_utc": products, "da": [mk[t]["day_ahead_price_eur_mwh"] for t in products],
                                    "spread": [mk[t]["spread_eur_mwh"] for t in products]}))
    ends_all += [t + pd.Timedelta(hours=1) for t in products]
tape = pd.concat(tape_parts, ignore_index=True)
ends = pd.DatetimeIndex(ends_all)

notices = {}
for p in sorted(feeds.glob("*-notices.json.gz")):
    for r in json.loads(gzip.decompress(p.read_bytes()))["rows"]:
        notices[(r["event_id"], r["version"])] = r
notice_rows = list(notices.values())

# ---- capture hooks ----
cap_struct, cap_shift, cap_book = {}, {}, {}
orig_predict, orig_drift, orig_book = core.predict, strategy_v2rb.drift_shift, strategy_v2rd.book


def predict_hook(model, day):
    out = orig_predict(model, day)
    I = core.imbalance_features(core.with_da_view(day), [c for c in core.EXTRA_COLS if c in model["I_names"]])
    I = I.reindex(columns=model["I_names"]).to_numpy()
    e = {t: v1.ridge_predict(m, I) for t, m in zip(core.TARGETS, model["imb"])}
    s_struct = model["c"][0] + sum(model["c"][k + 1] * e[t] for k, t in enumerate(core.TARGETS))
    dv = core.with_da_view(day)
    t = pd.to_datetime(day["delivery_utc"], utc=True)
    for i, ts in enumerate(t):
        r = {f"e_{k}": float(v[i]) for k, v in e.items()}
        r.update(s_struct=float(s_struct[i]), s_final_noshift=float(out[0][i]), d_hat=float(out[1][i]),
                 solar_da=float(dv["solar_da"].iloc[i]), wind_da=float(dv["wind_da"].iloc[i]),
                 load_da=float(dv["load_da"].iloc[i]), thermal_announced=float(day["thermal_announced_mw"].iloc[i]),
                 solar_installed=float(day["solar_installed_mw"].iloc[i]), wind_installed=float(day["wind_installed_mw"].iloc[i]),
                 extras_used=bool(all(c in model["I_names"] for c in core.EXTRA_COLS)))
        for tech in core.TECHS:
            r[f"{tech}_eq"] = float(np.mean([day[f"{tech}_forecaster_{k}"].iloc[i] for k in (1, 2, 3, 4)]))
        cap_struct[ts] = r
    return out


def drift_hook(brief, spreads, pred, k=None):
    s = orig_drift(brief, spreads, pred, k)
    cap_shift[pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D")] = s
    return s


def book_hook(brief, pred, shift):
    for p, s, dh in zip(brief["products"], pred["s_hat"], pred["d_hat"]):
        cap_book[pd.Timestamp(p).tz_convert("UTC")] = {"s_final": float(s), "dbias": float(shift), "d_hat": float(dh)}
    return orig_book(brief, pred, shift)


rec = []
all_orders = {}
empty_seed = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
strategy_v2rd._DHAT.clear(); strategy_v2rd._loaded = False; _v2rb_core._live.clear()
with (patch.object(strategy_v2rd, "dhat_file", return_value=None),
      patch.object(_v2rb_core, "_seed", return_value=empty_seed),
      patch.object(_v2rb_core, "live_file", return_value=None, create=True),
      patch.object(core, "predict", predict_hook),
      patch.object(strategy_v2rb, "drift_shift", drift_hook),
      patch.object(strategy_v2rd, "book", book_hook)):
    for day, brief0 in zip(days, briefs):
        brief = deepcopy(brief0)
        if extras:
            fj = json.loads(gzip.decompress((feeds / f"{day.date()}-forecasts.json.gz").read_bytes()))
            brief["_forecasts"], brief["_notices"] = fj["rows"], notice_rows
        cutoff = ends.searchsorted(pd.Timestamp(brief["simulated_gate_at"]), side="right")
        spreads = tape.iloc[:cutoff].copy()
        hit_before = set(cap_book)
        orders = strategy_v2rs.decide(brief, spreads)
        all_orders[str(day.date())] = [dict(o) for o in orders]
        net = {pd.Timestamp(p).tz_convert("UTC"): 0.0 for p in brief["products"]}
        cnt = dict.fromkeys(net, 0)
        for o in orders:
            k = pd.Timestamp(o["delivery_utc"]).tz_convert("UTC")
            net[k] += (1 if o["side"] == "buy" else -1) * o["volume_mw"]
            cnt[k] += 1
        for p in brief["products"]:
            t = pd.Timestamp(p).tz_convert("UTC")
            r = {"delivery_utc": t, "day": str(day.date()), "net_mw": net[t], "n_orders": cnt[t],
                 "shift": cap_shift.get(day), "book_hit": t in cap_book}
            r.update(cap_struct.get(t, {})); r.update(cap_book.get(t, {}))
            rec.append(r)
        if str(day.date())[-2:] == "01":
            print(day.date(), flush=True)
df = pd.DataFrame(rec)
df.to_parquet(out_path)
pickle.dump(all_orders, open(out_path + ".orders.pkl", "wb"))
print(out_path, df.shape, "book_hit", df.book_hit.mean(), "struct", df.s_struct.notna().mean(), "extras_used", df.get("extras_used").mean())
