"""Sanity checks of the panel + lib against live180_incr and the logged live PnL.

  .venv/bin/python -I research/adaptive_buckets/sanity.py > research/adaptive_buckets/out_sanity.txt
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402

P = lib.load_panel()
dper = P.groupby("day").era.first()
print("eras:", {e: f"{g.day.min()}..{g.day.max()} ({g.day.nunique()} d)" for e, g in P.groupby("era", sort=False)})

# 1. baseline live book (80/40) per era, proxy k 0.0195 and 0.03
for k in (0.0195, 0.03):
    d = lib.daily(P, lib.proxy_pnl(P, lib.base_book(P), k))
    print(f"\nbaseline live book 80/40, proxy k {k}: EUR/day")
    for e in ("hist", "r1", "r2", "r3"):
        print(f"  {e:4s} {lib.fmt(lib.stats(d[dper.reindex(d.index) == e]))}")

# 2. LOO shape (live book minus shape off) under old 40/20 and current 80/40; pre-r3 window = live180_incr's
pre = (P.day >= "2025-07-31") & (P.day < "2026-11-23")
for jd, jn in ((40.0, 20.0), (80.0, 40.0)):
    for k in (0.02,):
        on = lib.daily(P, lib.proxy_pnl(P, lib.base_book(P, jump_day=jd, jump_night=jn, cap=180), k))
        off = lib.daily(P, lib.proxy_pnl(P, lib.base_book(P, shape_mw=0, jump_day=jd, jump_night=jn, cap=180), k))
        dd = on - off
        print(f"\nLOO shape, jump {jd:g}/{jn:g}, proxy k {k}, cap 180 everywhere (as live180_incr):")
        for e in ("hist", "r1", "r2", "r3"):
            print(f"  {e:4s} {lib.fmt(lib.stats(dd[dper.reindex(dd.index) == e]))}")
        # era-cap version
        on = lib.daily(P, lib.proxy_pnl(P, lib.base_book(P, jump_day=jd, jump_night=jn), k))
        off = lib.daily(P, lib.proxy_pnl(P, lib.base_book(P, shape_mw=0, jump_day=jd, jump_night=jn), k))
        dd = on - off
        print("  era caps:", "  ".join(f"{e} {lib.stats(dd[dper.reindex(dd.index) == e])['mean']:+.0f} "
                                       f"(t{lib.stats(dd[dper.reindex(dd.index) == e])['t']:+.2f})" for e in ("r1", "r2", "r3")))

# 3. re-clear LOO shape on curve days (jump 80/40, k 0.02), r2+r3 only
sub = P[P.era.isin(["r2", "r3"])].copy()
books = {"on": lib.base_book(sub, cap=180), "off": lib.base_book(sub, shape_mw=0, cap=180)}
da2, base, full = lib.reclear_da(sub, books)
ok = np.isfinite(base)
print(f"\nre-clear: full curve days {len(full)} (r3 {sum(dper[d] == 'r3' for d in full)}), "
      f"|DA(curve)-DA| median {np.nanmedian(np.abs(base - sub.da.to_numpy())):.3f}")
on = lib.daily(sub, lib.reclear_pnl(sub, books["on"], da2["on"], 0.02))
off = lib.daily(sub, lib.reclear_pnl(sub, books["off"], da2["off"], 0.02))
dd = (on - off)[lambda s: s.index.isin(full)]
for e in ("r2", "r3"):
    print(f"  LOO shape re-clear 80/40 {e}: {lib.fmt(lib.stats(dd[dper.reindex(dd.index) == e]))}")

# 4. proxy daily PnL vs logged live PnL (runs/live/pnl.jsonl, last revision per day) on r3
L = {}
for line in open(lib.ROOT / "runs/live/pnl.jsonl"):
    r = json.loads(line)
    if r.get("voided_by") is None and r.get("pnl_eur") is not None:
        L[r["day"]] = float(r["pnl_eur"])
L = pd.Series(L)
r3 = P[P.era == "r3"]
# (a) the book actually traded = logged net n; proxy with q = n should reproduce the logged pnl on settled days
own = lib.daily(r3, r3.n.to_numpy() * r3.y.to_numpy())
pr = lib.daily(r3, lib.proxy_pnl(r3, lib.base_book(r3), 0.0195))
j = pd.concat([L.rename("live"), own.rename("n_y"), pr.rename("proxy")], axis=1, join="inner")
print(f"\nr3 overlap with pnl.jsonl: {len(j)} days ({j.index.min()}..{j.index.max()})")
print(f"  corr(live, sum n*y) {j.live.corr(j.n_y):.3f}  mean live {j.live.mean():+.0f}  mean n*y {j.n_y.mean():+.0f}")
print(f"  corr(live, proxy 80/40 book) {j.live.corr(j.proxy):.3f}  mean proxy {j.proxy.mean():+.0f}")
for a, b in (("2026-11-23", "2027-03-07"), ("2027-03-08", "2027-04-04")):
    x = j[(j.index >= a) & (j.index <= b)]
    print(f"  {a}..{b} n{len(x)} corr(live, proxy) {x.live.corr(x.proxy):.3f}")
# (b) logged-book proxy: rebuild what was live at the time (beta from strategy, tilts as logged) -> S_log book
beta = r3.strategy.str.extract(r"-b([\d.]+)-")[0].astype(float).fillna(0.025).to_numpy()
qlog = np.clip(beta / (2 * lib.K_REAL) * r3.S_log.to_numpy(), -180, 180)
qlog = np.where(r3.h.to_numpy() < 6, 0.0, qlog)
pl = lib.daily(r3, lib.proxy_pnl(r3, qlog, 0.0195))
j2 = pd.concat([L.rename("live"), pl.rename("plog")], axis=1, join="inner")
print(f"  corr(live, proxy of the book live at the time [β from name, S_log, night off]) {j2.live.corr(j2.plog):.3f}")
