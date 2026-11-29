"""Step 1: hourly profile of DA − D̂ on live (runs/live/v2rd_dhat.jsonl × DA from sf_r8_sb hourly frame) and on
history (research/spring_check/wf_v2rb_feeds.parquet: walk-forward v2rb d_hat, d_bias). Stability across halves/months.
Run: .venv/bin/python -I research/sf_r8_hf/profile.py  -> out/profile.txt"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
HOURLY = Path("/tmp/sf_r8/main_copy_sf_r8_sb/out/hourly.parquet")  # sf_r8_sb decomp frame (data/krejzac, ≤ 07-20)

def live():
    d = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
    d["t"] = pd.to_datetime(d.delivery_utc, utc=True); d = d.drop_duplicates("t", keep="last")
    H = pd.read_parquet(HOURLY); H["t"] = pd.to_datetime(H.t, utc=True)
    x = H.merge(d[["t", "d_hat"]], on="t")
    x = x[x.cap == 60].copy(); x["r"] = x.da - x.d_hat; x["hour"] = x.t.dt.hour
    return x

def hist():
    h = pd.read_parquet(ROOT / "research/spring_check/wf_v2rb_feeds.parquet")
    h["t"] = pd.to_datetime(h.delivery_utc, utc=True)
    h = h[(h.t >= "2023-07-01") & h.d_hat.notna()].copy(); h["r"] = h.da - h.d_hat; h["day"] = h.t.dt.strftime("%Y-%m-%d")
    h["hour"] = h.t.dt.hour; return h

BLK = [(0, 5), (6, 9), (10, 15), (16, 19), (20, 23)]
def blk(h): return next(f"{a:02d}-{b:02d}" for a, b in BLK if a <= h <= b)

def report(x, lab, out):
    x = x.copy(); x["blk"] = x.hour.map(blk)
    days = sorted(x.day.unique()); mid = days[len(days) // 2]
    x["half"] = np.where(x.day < mid, "H1", "H2")
    # demeaned by day: profile shape net of the daily level (that's what a per-hour vs global bias changes)
    x["rd"] = x.r - x.groupby("day").r.transform("mean")
    out.append(f"== {lab}: {len(days)} d {days[0]}..{days[-1]}, mean DA−D̂ {x.r.mean():+.2f}, sd {x.r.std():.1f}")
    t = x.groupby("blk").agg(r=("r", "mean"), rd=("rd", "mean"), sd=("rd", "std"), n=("rd", "size"))
    t["t"] = t.rd / (t.sd / np.sqrt(t.n / 24 * len(BLK)))  # rough; blocks share days
    for hv in ("H1", "H2"):
        t[hv] = x[x.half == hv].groupby("blk").rd.mean()
    out.append(t.round(2).to_string())
    m = x.assign(ym=x.day.str[:7]).groupby(["ym", "blk"]).rd.mean().unstack().round(1)
    out.append("monthly demeaned profile:\n" + m.to_string())
    hp = x.groupby(["half", "hour"]).rd.mean().unstack(0)
    out.append(f"hour-of-day profile corr H1 vs H2: {hp.H1.corr(hp.H2):+.3f}; per-hour sd of profile {hp.mean(axis=1).std():.2f}")
    # month-to-month stability: corr of each month's 24 h profile with the previous month's
    mh = x.assign(ym=x.day.str[:7]).groupby(["ym", "hour"]).rd.mean().unstack()
    cc = [mh.iloc[i].corr(mh.iloc[i - 1]) for i in range(1, len(mh))]
    out.append(f"month→next-month profile corr: median {np.median(cc):+.2f}, min {np.min(cc):+.2f}, n {len(cc)}")

out = []
L = live(); report(L, "LIVE 60 MW (D̂ from v2rd_dhat.jsonl)", out)
report(L[L.hour >= 6], "LIVE 60 MW, 06-23 only", out)
report(hist(), "HISTORY wf_v2rb (2023-07..2024-12)", out)
(HERE / "out/profile.txt").write_text("\n".join(out)); print("\n".join(out))
