"""Hourly panel 2023-05..2026-02-07: realised spread, base Ŝ' (the book's Ŝ incl. v2rb drift [+ thermal live]), gate
outlook consensus (mean of 4 forecasters) -> /tmp/sfsl/panel.parquet.
hist base = r3 'on' (= recorded v2rd Ŝ) + drift (as research/sf_r3/arch_eval.py 'on' arm);
live base = r3 ON + drift + thermal (as research/sf_r3/eval.py SH['on'], the live book proxy)."""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
from bot import backtest as bk, _v2rb_core as cb
import livedata as ld

arch = bk.newest_archive(bk.DEFAULT_HISTORY)
prices = bk.load_prices(arch); spdf_h = prices.loc[prices.spread.notna(), ["delivery_utc", "spread"]].reset_index(drop=True)
A = pd.read_parquet("/tmp/sfrefit2/r3_arch_all.parquet").set_index("delivery_utc")
def drift(S, spdf):
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in sorted(S.index.floor("D").unique())}
    return S + S.index.floor("D").map(sh).to_numpy()
H = pd.DataFrame({"base": drift(A.on, spdf_h), "da_hat": A.d_hat})
H = H.join(prices.set_index("delivery_utc")[["spread", "da"]]); H["src"] = "hist"
o = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(arch / "outlook_hourly/*.parquet")))])
o["delivery_utc"] = pd.to_datetime(o.delivery_utc, utc=True); o = o.set_index("delivery_utc")

lsp = ld.live_spreads(); spdf_l = lsp[["delivery_utc", "spread"]]
X = pd.read_parquet("/tmp/sfrefit2/r3_arms.parquet")
L = pd.DataFrame({"base": drift(X.on, spdf_l) + X.th}); L["da_hat"] = np.nan
L = L.join(lsp.set_index("delivery_utc")[["spread", "da"]]); L["src"] = "live"
out, _, _ = ld.round_data()
lo = pd.DataFrame(list(out.values())); lo["delivery_utc"] = pd.to_datetime(lo.delivery_utc, utc=True); lo = lo.set_index("delivery_utc")

P = pd.concat([H, L]).sort_index()
O = pd.concat([o, lo]); O = O[~O.index.duplicated(keep="last")]
for tech in ("load", "wind", "solar"):
    P[tech] = O[[f"{tech}_forecaster_{i}" for i in range(1, 5)]].astype(float).mean(axis=1).reindex(P.index)
P["netload"] = P.load - P.wind - P.solar
P.to_parquet("/tmp/sfsl/panel.parquet")
print(P.groupby("src").agg(n=("base", "size"), first=("base", lambda s: s.index.min()), last=("base", lambda s: s.index.max()),
      spread_na=("spread", lambda s: s.isna().sum()), nl_na=("netload", lambda s: s.isna().sum())))
