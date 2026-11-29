"""rev_provider re-clear: accuracy-weighted provider revisions as increments over the live 2a9c2b4 book (NEW).

Machinery = research/audit_2a9c2b4/h2h.py (frame, R̂ with EWMA bias, q_live, 2a9c2b4 ladder, own-book strip, 1:1 re-clear).
Changes: harness base extended to 2027-09-23 (/tmp/rev_provider/h/base.parquet, built by prep.py here), own books from
/tmp/sf_live_bak_0456/pnl.jsonl (04:56 backup of the old local runs/live log to 2027-04-04; runs/live was
rewritten after 04:56 and no longer holds 2026-08..2027-03) + VM log, only NEW and the pre-registered variants (README), plus per-day signals for the diagnostic.
  .venv/bin/python -I research/rev_provider/reclear.py   -> /tmp/rev_provider/rc.parquet, /tmp/rev_provider/sig.parquet
"""
import glob, importlib.util, itertools, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
sys.path.insert(0, str(ROOT))
TMP = Path("/tmp/rev_provider"); TMP.mkdir(exist_ok=True)
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "2a9c2b4:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = TMP / "new_rmm.py"; p.write_text(src)
sp = importlib.util.spec_from_file_location("uni_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT
from bot.features import PROVIDERS

df = rc.frame()
print("frame", df.delivery_utc.min(), df.delivery_utc.max(), flush=True)

# ---- realised fundamentals (wind_mw, demand_mw) from the same GET round-data caches
real = {}
for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
    for r in json.load(open(f)).get("realised_fundamentals") or []:
        if r.get("realised_available"):
            real[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = (r["wind_mw"], r["demand_mw"])
RL = pd.DataFrame([(t, a, b) for t, (a, b) in real.items()], columns=["delivery_utc", "wind_real", "load_real"])
df = df.merge(RL, on="delivery_utc", how="left")


def ew_bias(df, tgt_col, pred_col, days=21, prior=2.0, hl=5.0):
    """copy of audit_2a9c2b4/h2h.py ew_bias (2a9c2b4 _causal_r_bias)."""
    t = df.delivery_utc.dt.tz_convert(None).to_numpy()
    tgt, pred, hr = df[tgt_col].to_numpy(float), df[pred_col].to_numpy(float), df.hour.to_numpy()
    out = np.full(len(df), np.nan)
    for d, idx in df.groupby("day").indices.items():
        gate = (pd.Timestamp(d) - pd.Timedelta(hours=12)).to_datetime64()
        m = (t + np.timedelta64(1, "h") <= gate) & (t >= gate - np.timedelta64(days, "D"))
        m &= np.isfinite(tgt) & np.isfinite(pred)
        if m.sum() < 72:
            continue
        res = tgt[m] - pred[m]; age = (gate - t[m]) / np.timedelta64(1, "D"); w = 0.5 ** (np.maximum(age, 0) / hl)
        gm = (w * res).sum() / w.sum()
        if abs(gm) > 100:
            continue
        for i in idx:
            mh = hr[m] == hr[i]
            b = ((w[mh] * res[mh]).sum() + prior * gm) / (w[mh].sum() + prior) if mh.sum() >= 3 else gm
            out[i] = np.clip(b, -100, 100)
    return out


vm = rc.core.fitted(int(rc.core.training_arrays()["t"].max()) + 1, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat_ew"] = 0.5 * (df.r_v2 + ew_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + ew_bias(df, "rt", "r_arch"))
F = df.set_index("delivery_utc")

# ---- per-day signals: revisions per provider, trailing-MSE weights (lag >= 2 days)
days = sorted(df.day.unique())
dser = pd.to_datetime(pd.Series(days))
se = {}  # (tech, provider) -> Series day -> mean squared error that day
for tech, rcol in (("wind", "wind_real"), ("load", "load_real")):
    for pr in PROVIDERS:
        e = (df[f"{tech}_{pr}"] - df[rcol]) ** 2
        se[(tech, pr)] = e.groupby(df.day).mean()


def weights(tech, day, N):
    D = pd.Timestamp(day)
    lo, hi = (D - pd.Timedelta(days=N + 1)).strftime("%Y-%m-%d"), (D - pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    m = []
    for pr in PROVIDERS:
        x = se[(tech, pr)]; x = x[(x.index >= lo) & (x.index <= hi)].dropna()
        if len(x) < 7:
            return np.full(4, 0.25)
        m.append(x.mean())
    iv = 1.0 / np.asarray(m)
    return iv / iv.sum()


def rev(tech, pr, day):
    a = F[f"{tech}_{pr}"].get(pd.Timestamp(day + " 00:00", tz="UTC"))
    b = F[f"{tech}_{pr}"].get(pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=1))
    return np.nan if a is None or b is None else float(a - b)


sig = []
for day in days:
    if day < "2025-07-01":
        continue
    r = dict(day=day)
    for tech in ("wind", "load"):
        rv = np.array([rev(tech, pr, day) for pr in PROVIDERS])
        for i, pr in enumerate(PROVIDERS):
            r[f"{tech}_rev{i+1}"] = rv[i]
        for N in (28, 56):
            w = weights(tech, day, N)
            for i in range(4):
                r[f"{tech}_w{N}_{i+1}"] = w[i]
            r[f"{tech}_revw{N}"] = float(w @ rv)
    sig.append(r)
S = pd.DataFrame(sig).set_index("day")
z_live = ((S[[f"wind_rev{i}" for i in range(1, 5)]].mean(1) - 300) / 2300)
jlz_live = np.clip(S.load_rev2 / 1200, -4, 4)
Z = pd.DataFrame(index=S.index)
Z["jz"] = z_live; Z["jlz"] = jlz_live
for N in (28, 56):
    Z[f"jz{N}"] = (S[f"wind_revw{N}"] - 300) / 2300
    Z[f"jlz{N}"] = np.clip(S[f"load_revw{N}"] / 1200, -4, 4)
Z["jlz_eq"] = np.clip(S[[f"load_rev{i}" for i in range(1, 5)]].mean(1) / 1200, -4, 4)
Z = Z.fillna(0.0)
S.join(Z).to_parquet(TMP / "sig.parquet")

# hourly residual for the diagnostic
df[["delivery_utc", "day", "hour", "rt", "r_hat_ew"]].to_parquet(TMP / "resid.parquet")

# ---- own books
books, nets = {}, {}
for line in itertools.chain(open("/tmp/sf_live_bak_0456/pnl.jsonl"), open("/tmp/sf_r3x/fresh/pnl_vm.jsonl")):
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

B = pd.read_parquet(TMP / "h/base.parquet").set_index("t")
cf = rc.curves()

mkt = lambda q: [] if abs(q) < 0.1 else [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
def q_live(r, h, cap):
    if h < 6:
        q = 40.0 * r.jz
    else:
        S_ = r.S if np.isfinite(r.S) else 0.0
        q = 0.025 * S_ / 0.039 + 2.0 * r.sh + 80.0 * r.jz * r.jw
    return float(np.clip(q, -cap, cap))
def lad(center, cap):
    rmm.M_START, rmm.M_END = 8.0, 44.0
    return rmm.convex_mm_ladder(center, cap, cap, 10, rc.LO, rc.HI)
def ne_of(jz, h):
    return 25.0 * jz if h < 6 else 12.0 * jz if h >= 18 else 0.0
def ld_of(jlz, h):
    return -6.0 * jlz * (1.0 if h < 12 else 0.5)

# variant -> (wind z column, load z column); mix handled separately
VAR = {"NEW": ("jz", "jlz"), "A28": ("jz28", "jlz"), "A56": ("jz56", "jlz"), "B28": ("jz", "jlz28"), "B56": ("jz", "jlz56"),
       "C28": ("jz28", "jlz28"), "C56": ("jz56", "jlz56"), "Beq": ("jz", "jlz_eq")}

rows = []
for day in sorted(set(B.day)):
    if day < "2025-07-31" or day not in books or day not in Z.index:
        continue
    f = cf.get(day)
    if not f:
        continue
    prods = json.loads(Path(f).read_text())["products"]
    cap = 180.0 if day >= rc.R180 else 60.0
    z = Z.loc[day]
    for pr in prods:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC"); h = t.hour
        if t not in F.index or t not in B.index:
            continue
        r = F.loc[t]; b = B.loc[t]
        if not np.isfinite(r.r_hat_ew) or not np.isfinite(r.rt):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); Sc = np.asarray(pr["cumulative_supply_mw"], float); Dc = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(h, [])
        Sb, Db = rc.strip(pp, Sc, Dc, live)
        q0 = q_live(b, h, cap)
        base = r.r_hat_ew + 0.60 * q0
        rr = dict(t=t, day=day, h=h, rt=r.rt, q_own=nets[day].get(h, 0.0), q0=q0)
        C = {n: lad(base + ne_of(z[a], h) + ld_of(z[l], h), cap) for n, (a, l) in VAR.items()}
        C["C56mix"] = lad(base + ne_of(0.5 * (z.jz + z.jz56), h) + ld_of(0.5 * (z.jlz + z.jlz56), h), cap)
        C["OWN"] = live
        for n, o in C.items():
            q, cpx = rc.reclear(pp, Sb, Db, o)
            rr[n + "|q"], rr[n + "|cp"] = q, cpx
        rows.append(rr)

R = pd.DataFrame(rows); R.to_parquet(TMP / "rc.parquet")
print("days", R.day.nunique(), R.day.min(), R.day.max(), flush=True)
# sanity: equal-weight live jz from the frame vs harness base jz
bj = B.groupby("day").jz.first()
j = pd.concat([Z.jz, bj], axis=1, join="inner").dropna()
print("live jz (frame) vs harness base jz: max abs diff", float((j.iloc[:, 0] - j.iloc[:, 1]).abs().max()), "n", len(j))
