import numpy as np, pandas as pd, json
h = pd.read_parquet("out/hourly.parquet")
print("parity hours ok", h.parity.mean(), "days fully ok", h.groupby("day").parity.all().mean(), "nan reclear", h[["live_f","prod_f","rec_f"]].isna().sum().to_dict())
okd = h.groupby("day").agg(p=("parity","all"), n=("live_f", lambda x: x.notna().all()), n2=("prod_f", lambda x: x.notna().all()), n3=("rec_f", lambda x: x.notna().all()))
good = okd[okd.p & okd.n & okd.n2 & okd.n3].index
print("days total", len(okd), "used (parity ok, no failed reclears)", len(good))
h = h[h.day.isin(good)].copy()
def nw(x, L=7):
    x = np.asarray(x, float); n = len(x); m = x.mean(); e = x - m
    v = e @ e / n
    for l in range(1, L + 1):
        v += 2 * (1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n
    return m / np.sqrt(v / n)
def pnl(b, K, conv):
    f, da = h[f"{b}_f"], h[f"{b}_da"]
    if conv == "spec": return f * (h.settle - da) - K * f * f
    return f * (h.settle - K * (f - h.act_mwh) - da)
res = []; blocks = {"UTC00-05": range(0, 6), "UTC06-11": range(6, 12), "UTC12-17": range(12, 18), "UTC18-23": range(18, 24), "UTC03-06 (CET04-08ish)": range(3, 7)}
for conv in ("spec", "harness"):
    for K in (0.0087, 0.02, 0.028, 0.066):
        h["pl"], h["pp"], h["pr"] = pnl("live", K, conv), pnl("prod", K, conv), pnl("rec", K, conv)
        d = h.groupby("day")[["pl", "pp", "pr"]].sum(); d.index = pd.to_datetime(d.index)
        for base in ("pl", "pp"):
            diff = d["pr"] - d[base]; s = diff.sort_values()
            trim = s.iloc[:-5].mean()
            mo = diff.groupby(diff.index.to_period("M")).mean()
            wk = diff.groupby(diff.index.to_period("W")).mean()
            blk = {k: float((h.assign(a=h.pr - h[base]).query("hour in @list(v)").groupby("day").a.sum()).mean()) for k, v in blocks.items()} if False else None
            hb = {}
            for k, v in blocks.items():
                sub = h[h.hour.isin(list(v))]
                hb[k] = float((sub["pr"] - sub[base]).groupby(sub.day).sum().mean())
            res.append(dict(conv=conv, K=K, base="live" if base == "pl" else "prod", n=len(d), rec=d.pr.mean(), basemean=d[base].mean(), diff=diff.mean(), t=nw(diff), pos=int((diff > 0).sum()), neg=int((diff < 0).sum()),
                            ex_top5=trim, mpos=int((mo > 0).sum()), mneg=int((mo < 0).sum()), wpos=int((wk > 0).sum()), wneg=int((wk < 0).sum()), **hb))
r = pd.DataFrame(res); r.to_csv("out/results.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(r.round(2).to_string())
print("actual receipts mean EUR/day", h.groupby("day").act_pnl.sum().mean())
print("live-book formula mean K=0 ", (h.live_f*(h.settle-h.live_da)).groupby(h.day).sum().mean())
s = pd.read_parquet("out/signals.parquet"); print(s.describe().round(2))
print("net MW mean|rec|, |prod|, |live|:", h.rec_f.abs().mean(), h.prod_f.abs().mean(), h.live_f.abs().mean())
