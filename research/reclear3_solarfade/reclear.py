"""Solar forecast anomaly fade as an increment over the CURRENT master book, on released DA curves.

Master book (bot/strategy.py at 624be24): v2rs book with shape 2 MW/EUR, jump 80/40 MW/z (day/night), beta 0.025,
executed through RHAT_UNIFIED_ALPHA 0.55: R_hat convex MM centred at R_hat + 0.55 * q_live (RHAT_BLEND off).

Candidate: c_h = clip(-G MW/GW * (provider-mean solar forecast D h - mean of that hour over D-15..D-2), +-40), h 06-19.
  *c  (code path): c added to tilt_mw, so q_live += c and the unified centre moves by 0.55 * c.
  *m  (extra leg): c sent as a separate market order on top of the unified ladder.
Re-clear: released curves, our logged live book stripped order by order, candidate re-inserted, all 24 h.
PnL/h = q * (rt - k * (q - q_own) - cp), cp = re-cleared DA (own DA impact included), k = RT impact.

  .venv/bin/python -I research/reclear3_solarfade/reclear.py > research/reclear3_solarfade/out_reclear.txt
Inputs: /tmp/sfrefit/rd_*.json (frame), /tmp/sf_rc3_solar/base.parquet (prep.py rebuilt from the 04:25 r3.csv),
runs/live/pnl.jsonl + /tmp/sf_r3x/fresh/pnl_vm.jsonl (own book), data/{orders_decode,sf_shadow}/curves (to 2027-07-30).
"""
import importlib.util, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:bot/strategy_rhat_mm.py"], capture_output=True, text=True, check=True).stdout
p = Path("/tmp/sf_rc3_solar/dep_rmm.py"); p.parent.mkdir(exist_ok=True); p.write_text(src)
sp = importlib.util.spec_from_file_location("dep_rmm", p); rmm = importlib.util.module_from_spec(sp); sp.loader.exec_module(rmm); rmm.ROOT = ROOT

START = "2026-11-23"
df = rc.frame()
print("frame", df.delivery_utc.min(), "..", df.delivery_utc.max(), flush=True)
t_end = int(rc.core.training_arrays()["t"].max()) + 1
vm = rc.core.fitted(t_end, False, rc.v2.LAM)
rec = rc.v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
df = df.merge(rec, on="delivery_utc", how="left")
s, d = rc.core.predict(vm, df); df["r_v2"] = d + s
df["r_arch"] = rmm._pred_ridge(rmm._arch_model(), rmm._build_arch_features(df))
df["r_hat"] = 0.5 * (df.r_v2 + rc.causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + rc.causal_hour_bias(df, "rt", "r_arch"))

# solar anomaly: provider mean (unweighted), per hour vs mean over D-15..D-2 (all forecasts known at D's gate)
df["sfc"] = df[[f"solar_{p}" for p in rc.PROVIDERS]].mean(axis=1)
SP = df.assign(dd=pd.to_datetime(df.day)).pivot_table(index="dd", columns="hour", values="sfc").asfreq("D")
DV = SP - SP.shift(2).rolling(14, min_periods=7).mean()
dev = pd.concat([DV.stack().rename("dev"), DV.shift(7).stack().rename("dev_pl")], axis=1).reset_index()
dev["day"] = dev.dd.dt.strftime("%Y-%m-%d")
df = df.merge(dev[["day", "hour", "dev", "dev_pl"]], on=["day", "hour"], how="left")
F = df.set_index("delivery_utc")

_b = pd.read_parquet("/tmp/sf_rc3_solar/base.parquet")
Q = pd.DataFrame(dict(day=_b.day.astype(str), h=_b.h.astype(int), s=_b.S.fillna(0.0), sh=_b.sh.fillna(0.0),
                      jz=_b.jz.fillna(0.0), w=_b.jw.fillna(0.0))).drop_duplicates(["day", "h"], keep="last").set_index(["day", "h"])
books, nets = {}, {}
for line in [*open(ROOT / "runs/live/pnl.jsonl"), *open("/tmp/sf_r3x/fresh/pnl_vm.jsonl")]:  # VM overrides local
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


def q_live(day, h, cap, extra=0.0):
    r = Q.loc[(day, h)]
    q = 40.0 * r.jz if h < 6 else 0.025 * r.s / 0.039 + 2.0 * r.sh + 80.0 * r.jz * r.w + extra
    return float(np.clip(q, -cap, cap))


def uni(center, cap):
    return rmm.convex_mm_ladder(center, cap, cap, 10, rc.LO, rc.HI)


rows, chk = [], []
for day, f in sorted(cf.items()):
    if day < START or day not in books:
        continue
    prods = json.loads(Path(f).read_text())["products"]
    for pr in prods:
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
        q_own = nets[day].get(h, 0.0)
        dv = float(r.dev) if np.isfinite(r.dev) else 0.0
        c = {G: (float(np.clip(-G * dv / 1000.0, -40, 40)) if 6 <= h <= 19 else 0.0) for G in (5, 10)}
        dp = float(r.dev_pl) if np.isfinite(r.dev_pl) else 0.0
        cpl = float(np.clip(-10 * dp / 1000.0, -40, 40)) if 6 <= h <= 19 else 0.0
        q0 = q_live(day, h, 180.0)
        base = uni(r.r_hat + 0.55 * q0, 180.0)
        C = {"CUR": base, "OWN": live}
        for G in (5, 10):
            C[f"SF{G}c"] = uni(r.r_hat + 0.55 * q_live(day, h, 180.0, c[G]), 180.0)
            C[f"SF{G}m"] = base + mkt(c[G])
        C["PL10c"] = uni(r.r_hat + 0.55 * q_live(day, h, 180.0, cpl), 180.0)  # placebo: D-7 anomaly
        C["PL10m"] = base + mkt(cpl)
        rec_ = dict(t=t, day=day, h=h, rt=r.rt, da=r.da, q_own=q_own, c10=c[10], dev=dv)
        for n, o in C.items():
            q, cp = rc.reclear(pp, Sb, Db, o)
            rec_[n + "|q"], rec_[n + "|cp"] = q, cp
        chk.append((abs(rec_["OWN|cp"] - r.da), abs(rec_["OWN|q"] - q_own)))
        rows.append(rec_)

R = pd.DataFrame(rows); R.to_parquet("/tmp/sf_rc3_solar/reclear.parquet")
C_ = np.array(chk)
print(f"self-check OWN re-clear: hours {len(C_)}, |cp-DA|<0.01 {np.mean(C_[:, 0] < 0.01):.3f}, |q-q_own|<0.5 {np.mean(C_[:, 1] < 0.5):.3f}")
print(f"days {R.day.nunique()} ({R.day.min()}..{R.day.max()}), mean |c10| 06-19 {R.c10[R.h.between(6, 19)].abs().mean():.1f} MW")
for G in (5, 10):
    for v in "cm":
        dq = (R[f"SF{G}{v}|q"] - R["CUR|q"])[R.h.between(6, 19)]
        cc = R.c10[R.h.between(6, 19)] * G / 10
        print(f"SF{G}{v}: fill slope dq/c {np.polyfit(cc, dq, 1)[0]:+.2f}, corr {np.corrcoef(cc, dq)[0, 1]:+.2f}, mean |dq| {dq.abs().mean():.1f}")


def daily(n, k):
    return (R[n + "|q"] * (R.rt - k * (R[n + "|q"] - R.q_own) - R[n + "|cp"])).groupby(R.day).sum()


def line(x):
    x = x.dropna()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x))
    return (f"n{len(x):3d} mean{x.mean():+7,.0f} t{t:+5.2f} ex5{x.sort_values().iloc[:-5].mean():+7,.0f} "
            f"worst{x.min():+8,.0f} ({x.idxmin()})")


W = [("ALL", START, "9999"), ("r3 11-23..04-04", "2026-11-23", "2027-04-05"), ("04-05..latest", "2027-04-05", "9999"), ("04-05..06-30", "2027-04-05", "2027-07-01"), ("OOS 07-01..", "2027-07-01", "9999"), ("Apr 05..", "2027-04-05", "2027-05-01"),
     ("May", "2027-05-01", "2027-06-01"), ("Jun", "2027-06-01", "2027-07-01"), ("Jul", "2027-07-01", "2027-08-01")]
for k in (0.02, 0.0087, 0.028):
    print(f"\n===== k={k}, 24 h, Δ vs CUR (master unified 0.55 book)")
    for wl, a, b in W:
        base = daily("CUR", k); base = base[(base.index >= a) & (base.index < b)]
        print(f"--- {wl}: CUR {line(base)}")
        for n in ("SF10c", "SF5c", "SF10m", "SF5m", "PL10c", "PL10m"):
            x = daily(n, k); x = x[(x.index >= a) & (x.index < b)]
            print(f"   {n:6s} Δ {line(x - base)}")
