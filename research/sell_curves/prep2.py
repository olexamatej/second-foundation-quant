"""Round 2 harness base: pre-tilt S_hat to 2027-12-11 from local files only (no VM, no API).

Same logic as /tmp/sf_r3x/fresh/h/prep.py, with fresh inputs:
  r3: data/mirror/r3.csv (krejzac mirror, delivery 2026-11-23..2027-12-11); r2: /tmp/sf_r3x/data/r2_*.csv (static)
  traded S_hat log: /tmp/sf_r3x/fresh/shat_all.jsonl (stale VM copy, to 2027-09-23) + runs/live/shat_final.jsonl
    (local writer, 2027-04-05..12-20; identical on the 4008 overlapping hours, max |d| 0.0)
  v2rb log (validation only): /tmp/sf_r3x/fresh/v2rb_all.jsonl + runs/live/v2rb_shat.jsonl
  live hour shape: /tmp/sf_r3x/fresh/alllog.txt + runs/live/bot.out ('hour shape:' line precedes its 'day=' line)
Output: /tmp/sell_curves2/base.parquet
  .venv/bin/python -I research/sell_curves/prep2.py
"""
import glob, json, re
from pathlib import Path
import numpy as np, pandas as pd

R = Path("/home/dev/projects/personal/second-foundation-quant")
OUT = Path("/tmp/sell_curves2"); OUT.mkdir(exist_ok=True)


def load():
    fs = sorted(glob.glob("/tmp/sf_r3x/data/r2_*.csv")) + [str(R / "data/mirror/r3.csv")]
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    df["t"] = pd.to_datetime(df["delivery_utc"], utc=True)
    df = df.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    df["day"] = df.t.dt.strftime("%Y-%m-%d"); df["h"] = df.t.dt.hour
    for g in ["wind", "solar", "load"]:
        F = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df[f"forecasts.{g}.forecasters_mw"]], float)
        for i in range(4):
            df[f"{g}_f{i}"] = F[:, i]
        df[f"{g}_da"] = df[f"forecasts.{g}.da_view_mw"]
        for i in range(4):
            df[f"{g}_d{i}"] = F[:, i] - df[f"{g}_da"]
    df["y"] = df["market.spread_eur_mwh"]; df["da"] = df["market.day_ahead_price_eur_mwh"]
    df["th_ann"] = df["forecasts.thermal.announced_mw"]; df["q_us"] = df["team.net_energy_mwh"]
    return df


df = load()
keep = ["t", "day", "h", "y", "q_us", "team.pnl_eur", "capacity_phase_mw"] + \
    [f"{g}_d{i}" for g in ["wind", "solar", "load"] for i in range(4)] + ["wind_da", "solar_da", "load_da", "th_ann", "da"]
H = pd.read_parquet(R / "research/deep_audit/r4_E2/out/shat_full.parquet").rename(columns={"delivery_utc": "t"})
rows = [json.loads(l) for f in ("/tmp/sf_r3x/fresh/shat_all.jsonl", R / "runs/live/shat_final.jsonl") for l in open(f)]
L = pd.DataFrame([(pd.Timestamp(p).tz_convert("UTC"), s, r["strategy"]) for r in rows for p, s in zip(r["products"], r["s_hat"])],
                 columns=["t", "s_post", "strat"]).drop_duplicates("t", keep="last")
m = df[keep + [f"wind_f{i}" for i in range(4)]].merge(H[["t", "s_final"]], on="t", how="left").merge(L, on="t", how="left")
m = m.dropna(subset=["y"]).reset_index(drop=True)
P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]; SH = {}
for d0 in pd.to_datetime(m.day.unique()):
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d0] = w_.mean() if len(w_) >= 7 else None
sh = np.array([(SH[pd.Timestamp(d)][h] if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h]) else 0.0)
               for d, h in zip(m.day, m.h)])
wm = m[[f"wind_f{i}" for i in range(4)]].mean(1)
key = pd.Series(wm.values, index=pd.MultiIndex.from_arrays([pd.to_datetime(m.day), m.h])); key = key[~key.index.duplicated()]
zD = {}
for d in sorted(set(pd.to_datetime(m.day))):
    a = key.get((d, 0)); b = key.get((d - pd.Timedelta(days=1), 23))
    zD[d] = (a - b - 300) / 2300 if (a is not None and b is not None and np.isfinite(a) and np.isfinite(b)) else np.nan
z = pd.to_datetime(m.day).map(zD).astype(float).values
w = np.where(m.h < 12, 1.0, np.where(m.h < 18, 0.5, 0.0)); C = 2 * 0.0195 / 0.025
st = m.strat.fillna("")
shp = np.where(st.str.contains("shape14x2"), 2.0, 0.0)
jmw = st.str.extract(r"-jump(\d+)")[0].astype(float).fillna(0).values
njump = st.str.contains("njump").values; night = (m.h < 6).values
LS, cur = {}, None
for f in ("/tmp/sf_r3x/fresh/alllog.txt", R / "runs/live/bot.out"):
    for l in open(f, errors="ignore"):
        l = l.strip()
        if l.startswith("hour shape:"):
            s = l[len("hour shape:"):].strip()
            cur = {} if s == "off" else {int(a): float(b) for a, b in (x.split(":") for x in s.split())}
        mm_ = re.search(r" day=(\d{4}-\d\d-\d\d) orders=", l)
        if mm_ and cur is not None:
            LS[mm_.group(1)] = cur; cur = None
print("live shape days", len(LS), min(LS), max(LS))
shu = np.array([(LS[d].get(int(h), 0.0) if d in LS else s_) for d, h, s_ in zip(m.day, m.h, sh)])
tilt = (shp * shu + jmw * np.nan_to_num(z) * w) * C
m["s_live"] = np.where(njump & night, np.nan, m.s_post - tilt)
V = pd.DataFrame([json.loads(l) for f in ("/tmp/sf_r3x/fresh/v2rb_all.jsonl", R / "runs/live/v2rb_shat.jsonl") for l in open(f)])
V["t"] = pd.to_datetime(V.delivery_utc, utc=True); V = V.drop_duplicates("t", keep="last")
mm = m.merge(V[["t", "s_hat"]].rename(columns={"s_hat": "v2rb"}), on="t", how="left")
for nm, a, b in (("all", "2000", "9999"), ("<=09-23", "2000", "2027-09-24"), ("09-24..", "2027-09-24", "9999")):
    sel = (tilt != 0) & ~night & mm.v2rb.notna().values & np.isfinite(mm.s_post.values) & (m.day >= a).values & (m.day < b).values
    if sel.sum() > 50:
        yy = (mm.s_post - mm.v2rb).values[sel]; xx = tilt[sel] / C
        bb = np.linalg.lstsq(np.c_[np.ones(sel.sum()), xx], yy, rcond=None)[0]
        print(f"tilt check {nm}: slope {bb[1]:.3f} (expect {C:.3f}) n{sel.sum()}")
m["S"] = np.where(m.t < pd.Timestamp("2026-10-12", tz="UTC"), m.s_final, m.s_live)
m.loc[njump & night, "S"] = 0.0
print(m.groupby(m.t.dt.to_period("M")).S.apply(lambda s: s.notna().mean()).tail(10).to_string())
print("last day", m.day.max(), "R3 days", m[m.t >= pd.Timestamp("2026-11-23", tz="UTC")].day.nunique())
m["sh"] = sh; m["jz"] = np.nan_to_num(z); m["jw"] = w
m.drop(columns=[f"wind_f{i}" for i in range(4)] + ["strat"]).to_parquet(OUT / "base.parquet")
