"""Increment tests of the pre-registered configs (PREREG.md) over the actual live net. Proxy + curve re-clear + placebo."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402

P = pd.read_parquet("/tmp/tja/panel.parquet"); P["net"] = P.net.fillna(0.0)
X = pd.read_parquet("/tmp/tja/signals2.parquet")
z = X.wz_live
wf = X.wz_wf
sl = z.where(wf.notna()).expanding(30).std().shift(2); sw = wf.expanding(30).std().shift(2)
wft = wf * sl / sw
P = P.join(pd.DataFrame({"z": z, "wft": wft}), on="day").dropna(subset=["z"])
P["w"] = np.where(P.h < 12, 1.0, np.where(P.h < 18, 0.5, 0.0)); P["c"] = np.where(P.h < 6, 40.0, 80 * P.w)
P["rt"] = P.da + P.y
eve = (P.h >= 18).values


def dq(name, zz):
    if name == "EVE20": return np.where(eve, 20 * zz, 0.0)
    if name == "EVE40": return np.where(eve, 40 * zz, 0.0)
    if name == "WFW": return np.nan_to_num(P.c.values * (P.wft.values - zz))
CF = ["EVE20", "EVE40", "WFW"]


def proxy(d, K):
    q1 = np.clip(P.net.values + d, -P.cap.values, P.cap.values); q0 = P.net.values
    v = (q1 - q0) * (P.y.values + K * q0) - K * (q1 ** 2 - q0 ** 2)
    return pd.Series(v).groupby(P.day.values).sum()


# re-clear
cv = {Path(f).stem.split("_")[1]: f for f in sorted(glob.glob(str(ROOT / "data/sf_shadow/curves/curves_*.json")))}
key = {(r.day, r.h): i for i, r in enumerate(P[["day", "h"]].itertuples(index=False))}
curv = {}
for day, f in cv.items():
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        i = key.get((t.strftime("%Y-%m-%d"), t.hour))
        if i is not None:
            curv[i] = (np.asarray(pr["price_eur_mwh"], float), np.asarray(pr["cumulative_supply_mw"], float),
                       np.asarray(pr["cumulative_demand_mw"], float))
ii = np.array(sorted(curv))
chk = np.array([clear(*curv[i])[0] for i in ii]); print("curve check |cp-da| median/p90:",
      np.nanmedian(abs(chk - P.da.values[ii])).round(2), np.nanpercentile(abs(chk - P.da.values[ii]), 90).round(2), "n", len(ii))


def reclear(d, k=0.0195):
    out = np.zeros(len(ii))
    for n, i in enumerate(ii):
        q0 = P.net.values[i]; q1 = float(np.clip(q0 + d[i], -P.cap.values[i], P.cap.values[i])); a = q1 - q0
        if abs(a) < 0.1: continue
        p, S, D = curv[i]
        if a > 0: D2, S2 = D + a, S
        else: D2, S2 = D, S - a
        cp = clear(p, S2, D2)[0]
        out[n] = q1 * (P.rt.values[i] - k * a - cp) - q0 * (P.rt.values[i] - P.da.values[i])
    return pd.Series(out).groupby(P.day.values[ii]).sum()


def st(v):
    v = v.dropna(); n = len(v)
    if n < 5: return "      n/a"
    return f"{v.mean():+6.0f}(t{v.mean() / (v.std() / np.sqrt(n)):+4.1f},n{n})"


def tt(v):
    return v.mean() / (v.std() / np.sqrt(len(v)))


def report(name, v, R2scale=1.0):
    r2 = v[v.index < "2026-11-23"]; r3 = v[v.index >= "2026-11-23"]; new = v[v.index > v.index.max()[:10]].iloc[:0]
    new = v.sort_index().iloc[-60:]
    ex5 = v.drop(v.nlargest(5).index)
    mon = v.groupby(v.index.str[:7]).sum(); ms = f"{(mon > 0).sum()}+/{(mon <= 0).sum()}-"
    zc = (tt(r2) + tt(r3)) / np.sqrt(2)
    return (f"{name:14s} all {st(v)} | R2 {st(r2)} | R3 {st(r3)} | new60 {st(new)} | ex5 {ex5.mean():+5.0f} | "
            f"worst {v.min() / 1e3:+5.1f}k | months {ms} | zc {zc:+.2f}")


res = {}
for K in (0.0195, 0.03):
    print(f"\n=== proxy K={K} (Δ vs live net, EUR/day)")
    for c in CF:
        v = proxy(dq(c, P.z.values), K); res[(c, K)] = v; print(report(c, v))
print("\n=== curve re-clear (released curves, realised k 0.0195)")
for c in CF:
    v = reclear(dq(c, P.z.values)); res[(c, "rc")] = v; print(report(c, v))
    m = v.groupby(v.index.str[:7]).mean().round(0); print("   months:", m.to_dict())

print("\n=== newest-60 blocks and by-quarter for EVE20 proxy K 0.0195")
v = res[("EVE20", 0.0195)]; print(v.groupby(pd.PeriodIndex(v.index, freq="Q")).agg(["mean", "count"]).round(0).T.to_string())

print("\n=== placebo: 200 circular day-shifts of z (proxy K 0.0195), full-sample mean vs real")
rng = np.random.default_rng(7); dz = pd.Series(z.dropna().values, index=z.dropna().index)
for c in CF:
    real = res[(c, 0.0195)].mean(); pl = []
    for _ in range(200):
        s = int(rng.integers(30, len(dz) - 30)); zs = pd.Series(np.roll(dz.values, s), index=dz.index)
        zz = P.day.map(zs).values
        if c == "WFW":  # shift both signals together
            ws = pd.Series(np.roll(wft.reindex(dz.index).values, s), index=dz.index); P["_w"] = P.day.map(ws)
            d = np.nan_to_num(P.c.values * (P._w.values - zz))
        else:
            d = dq(c, zz)
        pl.append(proxy(d, 0.0195).mean())
    pl = np.array(pl); print(f"  {c}: real {real:+.0f}, placebo mean {pl.mean():+.0f} p95 {np.percentile(pl, 95):+.0f}, "
                             f"share >= real {(pl >= real).mean():.3f}")
