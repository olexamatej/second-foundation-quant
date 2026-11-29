"""Independent adversarial re-clear of the rhat-mm candidate (teammate commit 966ec86).

Read-only. No API calls, no bot/ edits. Inputs (all GET caches already on disk):
  /tmp/sfrefit/rd_*.json            round data: known-at-gate outlook + DA + settlement (to 2027-02-17)
  data/orders_decode/curves, data/sf_shadow/curves   released DA curves (union, to 2027-02-14)
  runs/live/pnl.jsonl               our logged per-order book (side, limit, MW) -> stripped exactly
The candidate module is loaded straight from git (966ec86:bot/strategy_rhat_mm.py) into /tmp.

  nice .venv/bin/python -I research/rhat_mm_verify/reclear.py > research/rhat_mm_verify/out_reclear.txt
"""
from __future__ import annotations

import glob
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/orders_decode"))
from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot.features import DA_WEIGHTS, PROVIDERS  # noqa: E402
from bot.impact import clear  # noqa: E402
import decode  # noqa: E402

LO, HI = -500.0, 4000.0
KS = (0.0087, 0.02, 0.028)
K_STRESS = 0.029
R180 = "2026-11-23"


def load_candidate():
    src = subprocess.run(["git", "-C", str(ROOT), "show", "966ec86:bot/strategy_rhat_mm.py"],
                         capture_output=True, text=True, check=True).stdout
    p = Path("/tmp/rhv/cand_strategy_rhat_mm.py")
    p.parent.mkdir(exist_ok=True)
    p.write_text(src)
    spec = importlib.util.spec_from_file_location("cand_rmm", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.ROOT = ROOT  # archive lookup relative to the repo
    return m


def frame() -> pd.DataFrame:
    out, mk = {}, {}
    for f in sorted(glob.glob("/tmp/sfrefit/rd_*.json")):
        d = json.load(open(f))
        for r in d.get("outlook") or []:
            out[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = r
        for r in d.get("market") or []:
            if r.get("realised_available") and r.get("settlement_price_eur_mwh") is not None:
                mk[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = (
                    r["day_ahead_price_eur_mwh"], r["settlement_price_eur_mwh"])
    o = pd.DataFrame(list(out.values()))
    o["delivery_utc"] = pd.to_datetime(o["delivery_start"], utc=True)
    o = o.drop(columns=[c for c in ("delivery_start", "delivery_end") if c in o]).drop_duplicates("delivery_utc", keep="last")
    m = pd.DataFrame([(t, a, b) for t, (a, b) in mk.items()], columns=["delivery_utc", "da", "rt"])
    df = o.merge(m, on="delivery_utc", how="inner").sort_values("delivery_utc").reset_index(drop=True)
    df["spread"] = df.rt - df.da
    df["day"] = df.delivery_utc.dt.strftime("%Y-%m-%d")
    df["hour"] = df.delivery_utc.dt.hour
    for tech in ("solar", "wind", "load"):
        df[f"{tech}_da"] = np.column_stack([df[f"{tech}_{p}"].to_numpy(float) for p in PROVIDERS]) @ DA_WEIGHTS[tech]
    return df


def causal_hour_bias(df, tgt_col, pred_col, days=14):
    """Independent re-implementation: per day D, gate = D-1 12:00; use hours with t+1h <= gate, t >= gate-14d."""
    t = df.delivery_utc.dt.tz_convert(None).to_numpy()
    tgt, pred, hr = df[tgt_col].to_numpy(float), df[pred_col].to_numpy(float), df.hour.to_numpy()
    out = np.full(len(df), np.nan)
    for d, idx in df.groupby("day").indices.items():
        gate = pd.Timestamp(d) - pd.Timedelta(hours=12)
        m = (t + np.timedelta64(1, "h") <= gate.to_datetime64()) & (t >= (gate - pd.Timedelta(days=days)).to_datetime64())
        m &= np.isfinite(tgt) & np.isfinite(pred)
        if m.sum() < 72:
            continue
        res = tgt[m] - pred[m]
        gm = res.mean()
        if abs(gm) > 100:
            continue
        for i in idx:
            mh = hr[m] == hr[i]
            b = (res[mh].sum() + 3 * gm) / (mh.sum() + 3) if mh.sum() >= 3 else gm
            out[i] = np.clip(b, -100, 100)
    return out


def own_books():
    """day -> hour -> [(side, limit, mw)], last non-voided submission per day; plus net fill."""
    books, nets = {}, {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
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
    return books, nets


def curves():
    files = {}
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))) + \
            sorted(glob.glob(str(ROOT / "data/sf_shadow/curves/curves_*.json"))):
        files.setdefault(Path(f).stem.split("_")[1], f)
    return files


def strip(p, S, D, orders):
    S2, D2 = S.copy(), D.copy()
    for side, lim, v in orders:
        if side == "buy":
            D2 -= np.where(p <= lim + 1e-6, v, 0.0)
        else:
            S2 -= np.where(p >= lim - 1e-6, v, 0.0)
    return np.maximum(S2, 0), np.maximum(D2, 0)


def reclear(p, S, D, orders):
    """Add limit orders to stripped step curves on the union price grid; return (net MW, clearing price)."""
    if not orders:
        return 0.0, clear(p, S, D)[0]
    g = np.unique(np.r_[p, [o[1] for o in orders]])
    i = np.searchsorted(p, g, side="right") - 1          # supply offered at or below g
    S2 = np.where(i >= 0, S[np.clip(i, 0, len(p) - 1)], 0.0)
    j = np.searchsorted(p, g, side="left")               # demand bid at or above g
    D2 = np.where(j < len(p), D[np.clip(j, 0, len(p) - 1)], 0.0)
    for side, lim, v in orders:
        if side == "buy":
            D2 = D2 + np.where(g <= lim + 1e-9, v, 0.0)
        else:
            S2 = S2 + np.where(g >= lim - 1e-9, v, 0.0)
    cp = clear(g, S2, D2)[0]
    q = 0.0
    for side, lim, v in orders:
        if side == "buy":
            q += v if lim > cp + 1e-6 else (0.5 * v if abs(lim - cp) <= 1e-6 else 0.0)
        else:
            q -= v if lim < cp - 1e-6 else (0.5 * v if abs(lim - cp) <= 1e-6 else 0.0)
    return q, cp


def combine(live, mm, cap=180.0):
    """Live book + MM ladder, MM scaled into the per-side room left, MM tranches that would cross live dropped."""
    lb = sum(v for s, _, v in live if s == "buy")
    ls = sum(v for s, _, v in live if s == "sell")
    max_lb = max([p for s, p, _ in live if s == "buy"], default=-np.inf)
    min_ls = min([p for s, p, _ in live if s == "sell"], default=np.inf)
    mb = [(s, p, v) for s, p, v in mm if s == "buy" and p < min_ls]
    ms = [(s, p, v) for s, p, v in mm if s == "sell" and p > max_lb]
    fb = min(1.0, max(0.0, cap - lb) / max(1e-9, sum(v for *_, v in mb)))
    fs = min(1.0, max(0.0, cap - ls) / max(1e-9, sum(v for *_, v in ms)))
    mb = [(s, p, v * fb) for s, p, v in mb if v * fb >= 0.1][: 10 - sum(1 for o in live if o[0] == "buy")]
    ms = [(s, p, v * fs) for s, p, v in ms if v * fs >= 0.1][: 10 - sum(1 for o in live if o[0] == "sell")]
    return list(live) + mb + ms


def stats(x: pd.Series) -> str:
    x = x.dropna()
    if len(x) < 3:
        return f"n{len(x)}"
    mo = x.groupby(x.index.str[:7]).sum()
    cum = x.cumsum()
    t = x.mean() / x.std(ddof=1) * np.sqrt(len(x))
    ex5 = x.sort_values().iloc[:-5].mean()
    return (f"n{len(x):3d} mean{x.mean():+8,.0f} t{t:+5.2f} ex5{ex5:+7,.0f} mo{int((mo > 0).sum())}+/{int((mo <= 0).sum())}- "
            f"SR{x.mean() / x.std() * np.sqrt(365):+5.2f} DD{(cum - cum.cummax()).min() / 1e3:+5.0f}k")


def main():
    rmm = load_candidate()
    df = frame()
    print(f"frame {df.delivery_utc.min()} .. {df.delivery_utc.max()}  rows {len(df)}")

    # --- forecasts exactly as the teammate verify builds them (frozen v2 + frozen 2023-24 arch Ridge) ---
    t_end = int(core.training_arrays()["t"].max()) + 1
    print("v2 training end:", pd.Timestamp(t_end, tz="UTC"))
    vm = core.fitted(t_end, False, v2.LAM)
    rec = v1.recent_spreads(df[["delivery_utc", "spread"]], df.delivery_utc.dt.floor("D"))
    df = df.merge(rec, on="delivery_utc", how="left")
    s, d = core.predict(vm, df)
    df["r_v2"] = d + s
    df["d_v2"], df["s_v2"] = d, s
    am = rmm._arch_model()
    df["r_arch"] = rmm._pred_ridge(am, rmm._build_arch_features(df))
    df["r_hat"] = 0.5 * (df.r_v2 + causal_hour_bias(df, "rt", "r_v2")) + 0.5 * (df.r_arch + causal_hour_bias(df, "rt", "r_arch"))
    df["r_v2b"] = df.r_v2 + causal_hour_bias(df, "rt", "r_v2")
    ok = df.day >= R180
    print("forecast skill on 180 MW window: corr(r_hat, rt) %.3f  MAE r_hat %.1f  MAE DA %.1f  corr(r_hat-da, spread) %.3f" % (
        np.corrcoef(df.r_hat[ok & df.r_hat.notna()], df.rt[ok & df.r_hat.notna()])[0, 1],
        (df.r_hat - df.rt)[ok].abs().mean(), (df.da - df.rt)[ok].abs().mean(),
        np.corrcoef((df.r_hat - df.da)[ok & df.r_hat.notna()], df.spread[ok & df.r_hat.notna()])[0, 1]))

    books, nets = own_books()
    cf = curves()
    F = df.set_index("delivery_utc")

    def mm(rh, cap, m0=None, m1=None, pw=None):
        old = (rmm.M_START, rmm.M_END, rmm.POWER)
        rmm.M_START, rmm.M_END, rmm.POWER = (m0 or old[0]), (m1 or old[1]), (pw or old[2])
        try:
            return rmm.convex_mm_ladder(rh, cap, cap, 10, LO, HI)
        finally:
            rmm.M_START, rmm.M_END, rmm.POWER = old

    cands = {
        "LIVE_logged": lambda r, live: live,
        "MM_cap180": lambda r, live: mm(r.r_hat, 180),
        "MM_cap120": lambda r, live: mm(r.r_hat, 120),
        "MM_v2only180": lambda r, live: mm(r.r_v2b, 180),
        "LIVE+MM120": lambda r, live: combine(live, mm(r.r_hat, 120)),
        "LIVE+MM60": lambda r, live: combine(live, mm(r.r_hat, 60)),
    }
    for m0, m1, pw in [(5, 60, 1.5), (20, 60, 1.5), (10, 40, 1.5), (10, 90, 1.5), (10, 60, 1.0), (10, 60, 2.5)]:
        cands[f"sens_{m0}-{m1}-p{pw}"] = (lambda a, b, c: (lambda r, live: mm(r.r_hat, 180, a, b, c)))(m0, m1, pw)

    rows, chk = [], []
    for day, f in sorted(cf.items()):
        if day < "2025-07-31" or day not in books:
            continue
        prods = json.loads(Path(f).read_text())["products"]
        cap = 180.0 if day >= R180 else 60.0
        try:
            dorders, _ = decode.extract_day(prods, cap)
            h = dorders[dorders.kind != "ambig"].assign(s=lambda x: np.where(x.side == "buy", 1, -1) * x.fill_mw)
            fld = h.groupby("hour").s.sum()
        except Exception:
            fld = pd.Series(dtype=float)
        for pr in prods:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t.hour < 6 or t not in F.index:
                continue
            r = F.loc[t]
            if not np.isfinite(r.r_hat):
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, [])
            Sb, Db = strip(p, S, D, live)
            q_own = nets[day].get(t.hour, 0.0)
            crowd = float(fld.get(t.hour, np.nan)) - q_own
            rec_ = dict(t=t, day=day, rt=r.rt, da=r.da, q_own=q_own, crowd=crowd)
            for name, fn in cands.items():
                q, cp = reclear(p, Sb, Db, fn(r, live))
                rec_[f"{name}|q"], rec_[f"{name}|cp"] = q, cp
            chk.append((day >= R180, abs(rec_["LIVE_logged|cp"] - r.da), abs(rec_["LIVE_logged|q"] - q_own)))
            rows.append(rec_)
    R = pd.DataFrame(rows)
    C = np.array(chk, dtype=float)
    for lab, msk in (("60MW", C[:, 0] == 0), ("180MW", C[:, 0] == 1)):
        print(f"self-check {lab}: hours {int(msk.sum())}, |cp-DA|<0.01 {np.mean(C[msk, 1] < 0.01):.3f}, "
              f"|q-q_own|<0.5 {np.mean(C[msk, 2] < 0.5):.3f}, median |cp-DA| {np.median(C[msk, 1]):.4f}")
    R.to_parquet("/tmp/rhv/reclear.parquet")

    def daily(name, k, m=1.0):
        q, cp = R[f"{name}|q"], R[f"{name}|cp"]
        rt = R.rt - (m - 1.0) * K_STRESS * R.crowd
        return (q * (rt - k * (q - R.q_own) - cp)).groupby(R.day).sum(min_count=1) if m == 1.0 else \
            (q * (rt - k * (q - R.q_own) - cp)).groupby(R.day).apply(lambda x: x.sum() if x.notna().all() else np.nan)

    names = list(cands)
    windows = [("180MW all", R180, "9999"), ("180MW 1st half", R180, "2027-01-04"), ("180MW 2nd half", "2027-01-04", "9999"),
               ("60MW-curves 2025", "2025-07-31", "2026-01-01"), ("60MW-curves 2026", "2026-01-01", R180)]
    for k in KS:
        print(f"\n===== k_RT={k}  (level per day | paired delta vs LIVE_logged)  hours 06-23")
        for wl, a, b in windows:
            print(f"--- {wl}")
            base = daily("LIVE_logged", k)
            base = base[(base.index >= a) & (base.index < b)]
            print(f"  {'LIVE_logged':18s} {stats(base)}")
            for n in names[1:]:
                x = daily(n, k)
                x = x[(x.index >= a) & (x.index < b)]
                print(f"  {n:18s} {stats(x)} | Δ {stats(x - base)}")
    print("\n===== crowd stress (realised' = realised - (m-1)*0.029*crowd_h, crowd decoded from curves), k=0.02")
    for m in (1.0, 1.7, 2.5):
        for wl, a, b in windows[:3]:
            base = daily("LIVE_logged", 0.02, m)
            base = base[(base.index >= a) & (base.index < b)]
            print(f"m={m} {wl}: LIVE {stats(base)}")
            for n in ("MM_cap180", "MM_cap120", "LIVE+MM120", "LIVE+MM60"):
                x = daily(n, 0.02, m)
                x = x[(x.index >= a) & (x.index < b)]
                print(f"   {n:12s} {stats(x)} | Δ {stats(x - base)}")


if __name__ == "__main__":
    main()
