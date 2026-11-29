"""Pre-registered candidates as increments over the CURRENT master book on released DA curves.

Master (bot/strategy.py @ 2a9c2b4): shape 2 MW/EUR, jump 80/40 MW/z, beta 0.025, executed through the unified R_hat MM
version ew5-nel-8-44: centre = r_blend_ew5 + 0.60*q_live + 25*jz (00-05) / 12*jz (18-23) + (-6)*jlz*(1 | 0.5 after 12h),
r_blend_ew5 = 0.5*(v2 + EWMA-5d bias) + 0.5*(arch + EWMA-5d bias), 21-day window, prior 2, ladder M 8..44 (HEAD module).
Candidates (cands.py), two implementations each:
  <c>c  code path: c added to q_live (tilt), unified centre moves by 0.60*c
  <c>m  extra leg: c as a separate market order on top of the unified ladder
PnL/h = q*(rt - k*(q - q_own) - cp); cp re-cleared DA (own impact included).

  .venv/bin/python -I research/sell_leaders/reclear.py > research/sell_leaders/out_reclear.txt
Inputs: /tmp/sfrefit/rd_*.json (frame), /tmp/sf_sell_leaders2/h/base.parquet (unchanged prep.py over r2 CSVs + data/mirror/r3.csv;
pre-tilt S_hat from the stale /tmp/sf_r3x/fresh/shat_all.jsonl, ends 2027-09-21), runs/live/pnl.jsonl +
/tmp/sf_sell_leaders2/pnl_vm.jsonl (stale 04:41 copy of the own-book log, ends 2027-09-21), data/{orders_decode,sf_shadow}/curves.
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sf_sell_leaders2")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "2a9c2b4:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = TMP / "dep_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("dep_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT
assert rmm.VERSION == "ew5-nel-8-44" and rmm.M_START == 8.0 and rmm.M_END == 44.0
ALPHA = 0.60
START, END = "2027-04-05", "2027-09-21"


def ew_bias(df, tgt_col, pred_col, days=21, hl=5.0, prior=2.0):
    """Per day D (gate D-1 12:00): EWMA (hl 5 d) per-UTC-hour bias over hours with t+1h <= gate within 21 d (as rmm._causal_r_bias)."""
    t = df.delivery_utc.dt.tz_convert(None).to_numpy()
    tgt, pred, hr = df[tgt_col].to_numpy(float), df[pred_col].to_numpy(float), df.hour.to_numpy()
    out = np.full(len(df), np.nan)
    for d, idx in df.groupby("day").indices.items():
        if d < "2027-03-01":
            continue
        gate = pd.Timestamp(d) - pd.Timedelta(hours=12)
        m = (t + np.timedelta64(1, "h") <= gate.to_datetime64()) & (t >= (gate - pd.Timedelta(days=days)).to_datetime64())
        m &= np.isfinite(tgt) & np.isfinite(pred)
        if m.sum() < 72:
            continue
        res = tgt[m] - pred[m]
        age = (gate.to_datetime64() - t[m]) / np.timedelta64(1, "D")
        w = 0.5 ** (np.maximum(age, 0) / hl)
        gm = np.sum(w * res) / w.sum()
        if abs(gm) > 100:
            continue
        for i in idx:
            mh = hr[m] == hr[i]
            b = (np.sum(w[mh] * res[mh]) + prior * gm) / (w[mh].sum() + prior) if mh.sum() >= 3 else gm
            out[i] = np.clip(b, -100, 100)
    return out


df = rc.frame()
print("frame", df.delivery_utc.min(), "..", df.delivery_utc.max(), flush=True)
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = 0.5 * (df.r_v2 + ew_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + ew_bias(df, "rt", "r_arch"))
# midnight load_forecaster_2 jump z (gate brief: D 00h vs D-1 23h)
lf = df.set_index("delivery_utc")["load_forecaster_2"]
jl = {}
for day in df.day.unique():
    a = lf.get(pd.Timestamp(day, tz="UTC")); b = lf.get(pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=1))
    jl[day] = float(np.clip((a - b) / 1200.0, -4, 4)) if (a is not None and b is not None and np.isfinite(a) and np.isfinite(b)) else 0.0
df["jlz"] = df.day.map(jl)
F = df.set_index("delivery_utc")

Cd = pd.read_parquet(ROOT / "data/sell_leaders/cands_hourly.parquet").set_index("t")
NAMES = ["U10", "S1", "S2", "S3", "S4", "PL_S1", "S4x2", "S4x4"]
_b = pd.read_parquet(TMP / "h/base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last").set_index(["day", "h"])
books, nets = {}, {}
for line in [*open(ROOT / "runs/live/pnl.jsonl"), *open(TMP / "pnl_vm.jsonl")]:  # VM overrides local
    try:
        r = json.loads(line)
    except Exception:
        continue
    if r.get("voided_by"):
        continue
    b, n = {}, {}
    for x in r.get("hours") or []:
        h = int(x["hour"])
        b.setdefault(h, []).append((x["side"], float(x["price"]), float(x["mw"])))
        n[h] = n.get(h, 0.0) + (1 if x["side"] == "buy" else -1) * float(x.get("filled") or 0.0)
    books[r["day"]], nets[r["day"]] = b, n
cf = rc.curves()


def mkt(q):
    return [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]


def q_live(day, h, extra=0.0):
    r = Q.loc[(day, h)]
    q = 40.0 * r.jz if h < 6 else 0.025 * r.s / 0.039 + 2.0 * r.sh + 80.0 * r.jz * r.w + extra
    return float(np.clip(q, -180, 180)), float(r.jz)


def centre(rh, q, jz, jlz, h):
    ex = (25.0 * jz if h < 6 else 12.0 * jz if h >= 18 else 0.0) + (-6.0) * jlz * (1.0 if h < 12 else 0.5)
    return rh + ALPHA * q + ex


def uni(c):
    return rmm.convex_mm_ladder(c, 180.0, 180.0, 10, rc.LO, rc.HI)


rows, chk = [], []
for day, f in sorted(cf.items()):
    if day < START or day > END or day not in books:
        continue
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or (day, h) not in Q.index:
            continue
        r = F.loc[t]
        if not (np.isfinite(r.r_hat) and np.isfinite(r.rt)):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float)
        D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, S, D, live)
        q0, jz = q_live(day, h)
        base = uni(centre(r.r_hat, q0, jz, r.jlz, h))
        O = {"CUR": base, "OWN": live}
        cc = {n: (float(Cd.at[t, n]) if t in Cd.index else 0.0) for n in NAMES}
        for n in NAMES:
            O[n + "c"] = uni(centre(r.r_hat, q_live(day, h, cc[n])[0], jz, r.jlz, h))
            O[n + "m"] = base + mkt(cc[n])
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=nets[day].get(h, 0.0), **{"c_" + n: v for n, v in cc.items()})
        for n, o in O.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[n + "|q"], rec_[n + "|cp"] = q, cp
        chk.append((abs(rec_["OWN|cp"] - r.da), abs(rec_["OWN|q"] - rec_["q_own"])))
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet(TMP / "reclear.parquet")
C_ = np.array(chk)
print(f"self-check OWN re-clear: hours {len(C_)}, |cp-DA|<0.01 {np.mean(C_[:, 0] < 0.01):.3f}, |q-q_own|<0.5 {np.mean(C_[:, 1] < 0.5):.3f}")
print(f"days {R.day.nunique()} ({R.day.min()}..{R.day.max()})")
for n in NAMES:
    for v in "cm":
        m = R["c_" + n].abs() > 0.1
        if m.sum() > 10:
            dq = (R[f"{n}{v}|q"] - R["CUR|q"])[m]
            print(f"  {n}{v}: fill slope dq/c {np.polyfit(R['c_' + n][m], dq, 1)[0]:+.2f}, mean |c| {R['c_' + n][m].abs().mean():.1f} on {m.mean():.0%} h")

kd = json.load(open(ROOT / "data/sell_leaders/regime_by_day.json"))


def daily(n, k):
    return (R[n + "|q"] * (R.rt - k * (R[n + "|q"] - R.q_own) - R[n + "|cp"])).groupby(R.day).sum()


def line(x):
    x = x.dropna(); t = x.mean() / x.std(ddof=1) * np.sqrt(len(x))
    return (f"n{len(x):3d} mean{x.mean():+7,.0f} t{t:+5.2f} ex5{x.sort_values().iloc[:-5].mean():+7,.0f} "
            f"worst{x.min():+8,.0f}")


W = [("04-05..09-21", "2027-04-05", "9999"), ("04-05..06-30", "2027-04-05", "2027-07-01"), ("May-Jun", "2027-05-01", "2027-07-01"),
     ("OOS 07-01..09-21", "2027-07-01", "9999"), ("fresh 07-31..09-21", "2027-07-31", "9999")]
res = []
for k in (0.02, 0.0087, 0.028):
    print(f"\n===== k={k}, 24 h, Δ vs CUR (master ew5-nel-8-44, alpha 0.60)")
    for wl, a, b in W:
        base = daily("CUR", k); base = base[(base.index >= a) & (base.index < b)]
        print(f"--- {wl}: CUR {line(base)}")
        for n in [x + v for x in NAMES for v in "cm"]:
            x = daily(n, k); x = x[(x.index >= a) & (x.index < b)] - base
            sel = x[[kd.get(i) == "one_sided_sell" for i in x.index]]
            print(f"   {n:7s} Δ {line(x)} | sell-days {sel.mean():+7,.0f} (n{len(sel)})")
            res.append(dict(k=k, win=wl, cand=n, mean=x.mean(), t=x.mean() / x.std(ddof=1) * np.sqrt(len(x)),
                            ex5=x.sort_values().iloc[:-5].mean(), sell=sel.mean(), n=len(x)))
pd.DataFrame(res).to_csv(Path(__file__).parent / "out_reclear.csv", index=False, float_format="%.3f")
