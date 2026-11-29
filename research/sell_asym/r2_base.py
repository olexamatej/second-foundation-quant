"""Round 2: extend the pre-tilt S_hat base (/tmp/sell_anat/base.parquet, ends 2027-09-15 11:00) to 2027-09-21 so the
re-clear covers the full curve window 04-05..09-21. Same formula as /tmp/sf_r3x/fresh/h/prep.py:
  S = s_post - (shape_mw*shape_live + jump_mw*z*w(h)) * 1.56, night (njump) S = 0,
s_post from the traded S_hat log (shat_all.jsonl, stale VM copy to 09-23: used only for this pre-tilt S history),
live shape from live_shape.json, z and the harness shape from the mirror r3.csv (data/mirror/r3.csv).
Checked against the existing base on the overlap 08-15..09-14 before use. Writes /tmp/sell_asym2/base.parquet.
"""
import json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_asym2"); TMP.mkdir(exist_ok=True)
c = pd.read_csv(ROOT / "data/mirror/r3.csv", low_memory=False)
m = pd.DataFrame({"t": pd.to_datetime(c.delivery_utc, utc=True), "y": pd.to_numeric(c["market.spread_eur_mwh"], errors="coerce")})
W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in c["forecasts.wind.forecasters_mw"]], float)
m["wm"] = W.mean(1)
m = m.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
key = m.set_index(["day", "h"]).wm
rows = [json.loads(l) for l in open("/tmp/sf_r3x/fresh/shat_all.jsonl")]
L = pd.DataFrame([(pd.Timestamp(p).tz_convert("UTC"), s, r["strategy"]) for r in rows for p, s in zip(r["products"], r["s_hat"])],
                 columns=["t", "s_post", "strat"]).drop_duplicates("t", keep="last")
LS = {d: {int(k): v for k, v in x.items()} for d, x in json.load(open("/tmp/sf_r3x/fresh/live_shape.json")).items()}
m = m.merge(L, on="t", how="left")
m = m[(m.day >= "2027-08-01") & (m.day <= "2027-09-21")].reset_index(drop=True)
out = []
for d, g in m.groupby("day"):
    d0 = pd.Timestamp(d)
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH = w_.mean() if len(w_) >= 7 else None
    a, b = key.get((d, 0)), key.get((str((d0 - pd.Timedelta(days=1)).date()), 23))
    z = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else 0.0
    for _, r in g.iterrows():
        h = r.h; sh = float(SH[h]) if SH is not None and np.isfinite(SH[h]) else 0.0
        st = r.strat if isinstance(r.strat, str) else ""
        shp = 2.0 if "shape14x2" in st else 0.0
        jm = float(pd.Series([st]).str.extract(r"-jump(\d+)")[0].fillna(0).iloc[0])
        w = 1.0 if h < 12 else 0.5 if h < 18 else 0.0
        shu = LS[d].get(h, 0.0) if d in LS else sh
        if "njump" in st and h < 6:
            S = 0.0
        else:
            S = r.s_post - (shp * shu + jm * z * w) * 1.56 if np.isfinite(r.s_post) else np.nan
        out.append(dict(t=r.t, day=d, h=h, y=r.y, S=S, sh=sh, jz=z, jw=w))
E = pd.DataFrame(out)
B = pd.read_parquet("/tmp/sell_anat/base.parquet")
chk = B.merge(E, on="t", suffixes=("", "_n"))
chk = chk[(chk.day >= "2027-08-15") & chk.S.notna() & chk.S_n.notna()]
print(f"overlap {chk.day.min()}..{chk.day.max()} n {len(chk)}: corr S {np.corrcoef(chk.S, chk.S_n)[0, 1]:.4f} "
      f"max|dS| {np.abs(chk.S - chk.S_n).max():.3f}; sh corr {np.corrcoef(chk.sh, chk.sh_n)[0, 1]:.4f}; "
      f"max|djz| {np.abs(chk.jz - chk.jz_n).max():.4f}")
keepB = B[B.t < pd.Timestamp("2027-09-15", tz="UTC")]
ext = E[E.t >= pd.Timestamp("2027-09-15", tz="UTC")]
N = pd.concat([keepB, ext], ignore_index=True).sort_values("t")
N.to_parquet(TMP / "base.parquet")
print("base", N.t.min(), N.t.max(), "S non-null to", N[N.S.notna()].t.max())
