"""Stage 1 (TUNING WINDOW ONLY, 2025-12-01..2026-04-25): fill-vs-€ frontier of ladder geometry on the HB14 baseline,
by UTC block × side, cap 60. One knob moved at a time from the live HB14 book (OFF 20, WEAK 13/10, FRAC .5, off_p 0, spc 1).
Also: on HB14-live log days (2026-09-10..10-02) the rebuilt BASE book must equal the logged orders (parity check; no PnL)."""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import geo  # noqa: E402
from geo import geo_book, pnl, blk, BLKN  # noqa: E402

F = pickle.load(open("/tmp/r4_E1/frame.pkl", "rb"))
TUNE = [r for r in F if "2025-12-01" <= r["day"] <= "2026-04-25" and r["hb_sft"] != 0.0]
print("tuning hours", len(TUNE), "days", len({r['day'] for r in TUNE}))

VAR = {"BASE": {}}
for o in (0, 10, 30, 40):
    VAR[f"off{o}"] = dict(off=o)
for w in (0, 20):
    VAR[f"woff{w}"] = dict(weak_off=w)
for f in (0.3, 0.7, 1.0):
    VAR[f"frac{f}"] = dict(frac=f)
for op in (-10, 5, 10):
    VAR[f"offp{op}"] = dict(off_p=op)
for sp in (0.5, 1.5):
    VAR[f"spc{sp}"] = dict(spc=sp)
for g in (-10, -5, 5, 10):  # whole book shift (both halves)
    VAR[f"all{g:+d}"] = dict(off=20 + g, weak_off=10 + g, off_p=g)

rows = []
for r in TUNE:
    sg = 1 if r["s"] > 0 else -1
    base = dict(day=r["day"], blk=blk(r["hour"]), side="B" if sg > 0 else "S", strong=abs(r["s"]) >= 13)
    for name, kw in VAR.items():
        net, q, e, pc = pnl(r, geo_book(r["s"], r["d_hb"], **kw))
        rows.append(dict(base, v=name, fill=abs(net), q=q, e=e))
X = pd.DataFrame(rows); X.to_parquet("/tmp/r4_E1/frontier_tune.parquet")
nd = X.day.nunique()
g = X.groupby(["v", "blk", "side"]).agg(fill=("fill", "sum"), q=("q", "sum"), e=("e", "sum"))
g["fr"] = g.fill / g.q; g["eur_mwh"] = g.e / g.fill; g["eur_d"] = g.e / nd
b = g.xs("BASE", level="v")
out = ["BASE (HB14, cap 60) tuning window by block×side: fill rate / €/MWh filled / €/day",
       b[["fr", "eur_mwh", "eur_d"]].round(2).rename(index=lambda i: BLKN[i] if isinstance(i, int) else i, level=0).to_string(), ""]
d = g.eur_d.unstack("v").sub(b.eur_d, axis=0).drop(columns="BASE")
fr = g.fr.unstack("v").sub(b.fr, axis=0).drop(columns="BASE")
d.index = [f"{BLKN[i]}{s}" for i, s in d.index]; fr.index = d.index
d.loc["TOTAL"] = d.sum()
out += ["Δ€/day vs BASE by block×side (one knob at a time):", d.round(0).astype(int).T.to_string(), "",
        "Δ fill rate vs BASE:", fr.round(3).T.to_string(), ""]
# paired daily t for whole-book variants
dd = X.groupby(["day", "v"]).e.sum().unstack()
tt = {v: geo.stats(dd[v] - dd["BASE"]) for v in dd if v != "BASE"}
out.append("whole-book daily paired Δ (tuning): " + "; ".join(f"{v} {s['d']:+.0f} t{s['t']:+.2f}" for v, s in tt.items()))
# parity on HB14-live log days
par = [r for r in F if "2026-09-10" <= r["day"] <= "2026-10-02"]
print("parity HB14-live hours", len(par))
(Path("/tmp/r4_E1/frontier.txt")).write_text("\n".join(out)); print("\n".join(out))
