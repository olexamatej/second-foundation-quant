"""Per-team daily PnL from leaderboard snapshots + beta to full_buy/hourly_bias vs us.
Inputs: data/leaderboard_snaps/snaps.jsonl (lb_poller.py), runs/live/leaderboard.jsonl (sparse top-5),
/tmp/sfm/teams.json (daily to 10-29), runs/live/pnl.jsonl (ours). Spreads via GET round_data (cached)."""
import json, os, sys, time
from datetime import date, timedelta
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
SN = ROOT / "data/leaderboard_snaps"
US = "bahnaci.cz"
LEAD = {"aLLMighty aLLMonds": "aLLMonds", "gex": "gex", "Els Quantre Fantàstics": "Els", "fritezovane opice": "opice", "Gaians": "Gaians", "2Good2BeTrue": "2Good"}

def spreads(last_day):
    p = SN / "spreads.json"; S = json.loads(p.read_text()) if p.exists() else {}
    need = [d for d in pd.date_range("2025-10-25", last_day).strftime("%Y-%m-%d") if len(S.get(d, {})) < 24]
    if need:
        sys.path.insert(0, str(ROOT / "kit")); from sf_hackathon_client import GameClient
        KEY = os.environ.get("SF_HACKATHON_API_KEY") or Path.home().joinpath(".config/sf-hackathon/api_key").read_text().strip()
        with GameClient("https://hackathon.ana.secfo.dev", KEY, timeout=60.0, max_retries=2) as c:
            i = 0
            while i < len(need):
                a = date.fromisoformat(need[i]); r = c.get_round_data(delivery_from=a, delivery_to=a + timedelta(days=3))
                hrs = {}
                for m in r.get("market", []):
                    if m.get("realised_available") and m.get("spread_eur_mwh") is not None:
                        ts = pd.Timestamp(m["delivery_start"]); hrs.setdefault(str(ts.date()), {}).setdefault(ts.hour, []).append(m["spread_eur_mwh"])
                for d, h in hrs.items():
                    S[d] = {str(k): float(np.mean(v)) for k, v in h.items()}  # partial days kept; refetched until 24h
                i += 3; time.sleep(1.0)
        p.write_text(json.dumps(S))
    return S

def bench(S, cap=60.0):
    """Benchmarks on the leaderboard release window W(d) = hours d 12:00 .. d+1 11:00 (snapshot as_of d+1 12:00 adds exactly this;
    verified against our hourly log). full_buy = cap*sum s; hourly_bias = cap*(sum s 06..16 - sum s 20..23) over hours inside W."""
    hs = {}
    for d, h in S.items():
        for k, v in h.items(): hs[pd.Timestamp(d) + pd.Timedelta(hours=int(k))] = v
    s = pd.Series(hs).sort_index(); rows = []
    for d in sorted(S):
        w = s[pd.Timestamp(d) + pd.Timedelta(hours=12): pd.Timestamp(d) + pd.Timedelta(hours=35)]
        if len(w) < 24: continue
        hr = w.index.hour
        rows.append(dict(day=d, full_buy=cap * w.sum(), hourly_bias=cap * (w[(hr >= 6) & (hr <= 16)].sum() - w[hr >= 20].sum())))
    return pd.DataFrame(rows).set_index("day").sort_index()

def ours():
    """Our PnL from runs/live/pnl.jsonl re-cut to the same noon-to-noon windows (complete windows only)."""
    H = {}
    for l in open(ROOT / "runs/live/pnl.jsonl"):
        j = json.loads(l)
        if j.get("voided_by") is not None: continue
        for h in j.get("hours") or []:
            if h.get("pnl") is not None:
                t = pd.Timestamp(j["day"]) + pd.Timedelta(hours=int(h["hour"])); H[t] = H.get(t, 0) + h["pnl"]
    s = pd.Series(H).sort_index(); s.index = (s.index - pd.Timedelta(hours=12)).strftime("%Y-%m-%d")
    g = s.groupby(level=0).sum(); days = sorted(g.index)
    return g.loc[days[1:-1]].rename("us_log")  # drop edge windows that may be partial

def snaps_daily():
    p = SN / "snaps.jsonl"
    if not p.exists(): return pd.DataFrame()
    X = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    rows = []
    for a, b in zip(X, X[1:]):
        da, db = pd.Timestamp(a["as_of_simulated_at"]).date(), pd.Timestamp(b["as_of_simulated_at"]).date()
        if (db - da).days != 1: continue
        game_day = str(db - timedelta(days=1))  # key d = window d 12:00 .. d+1 11:00 (released by as_of d+1 12:00)
        for t, v in b["teams"].items():
            if t in a["teams"]: rows.append(dict(day=game_day, team=t, pnl=v - a["teams"][t]))
    return pd.DataFrame(rows).pivot(index="day", columns="team", values="pnl") if rows else pd.DataFrame()

def blocks():
    """Coarse blocks 10-29..now: teams.json overall cumulative as base, then sparse top-5 snapshots + poller snaps."""
    T = json.load(open("/tmp/sfm/teams.json"))
    base_day = max(d["day"] for d in T["daily"] if d.get("complete"))
    cum = {base_day: {t["team_name"]: sum(dd["published_pnl_eur"].get(t["team_id"], 0) for dd in T["daily"] if dd.get("complete")) for t in T["teams"]}}
    for l in open(ROOT / "runs/live/leaderboard.jsonl"):
        j = json.loads(l); d = str(pd.Timestamp(j["as_of"]).date() - timedelta(days=1))
        if d > base_day: cum.setdefault(d, {}).update({t[1]: t[2] for t in j.get("top5", [])} | {US: j["pnl_eur"]})
    p = SN / "snaps.jsonl"
    if p.exists():
        for l in p.read_text().splitlines():
            j = json.loads(l); cum[str(pd.Timestamp(j["as_of_simulated_at"]).date() - timedelta(days=1))] = j["teams"]
    return base_day, cum

def beta(y, x):
    m = y.notna() & x.notna(); y, x = y[m], x[m]
    if len(y) < 5: return np.nan, np.nan, len(y)
    X = np.c_[np.ones(len(x)), x]; b, *_ = np.linalg.lstsq(X, y, rcond=None); e = y - X @ b
    se = np.sqrt(e @ e / (len(y) - 2) / ((x - x.mean()) ** 2).sum()); return b[1], b[1] / se, len(y)

if __name__ == "__main__":
    base_day, cum = blocks(); days = sorted(cum); last = days[-1]
    B = bench(spreads(last)); U = ours()
    D = snaps_daily()
    print(f"base {base_day}; checkpoints {len(days)}; last game day {last}; poller daily rows {len(D)}")
    # day-key check: our snapshot diffs vs our own log
    if len(D) and US in D:
        j = pd.concat([D[US], U], axis=1, join="inner").dropna()
        for lag in (0,):
            jj = pd.concat([D[US].rename(lambda d: str(date.fromisoformat(d) + timedelta(days=lag))), U], axis=1, join="inner").dropna()
            if len(jj) > 2: print(f"  key check lag {lag:+d}: n {len(jj)} max|diff| {np.abs(jj.iloc[:,0]-jj.iloc[:,1]).max():.0f}")
    # blocks
    rows = []; prev = base_day
    for d in days[1:]:
        a, b = cum[prev], cum[d]
        rng = [x for x in B.index if prev < x <= d]
        r = dict(start=str(date.fromisoformat(prev) + timedelta(days=1)), end=d, n=len(rng), full_buy_k=B.loc[rng, "full_buy"].sum() / 1e3 if rng else np.nan,
                 hbias_k=B.loc[rng, "hourly_bias"].sum() / 1e3 if rng else np.nan, us_log_k=U.reindex(rng).sum() / 1e3)
        for t, ab in {**LEAD, US: "us"}.items():
            r[ab + "_k"] = (b[t] - a[t]) / 1e3 if t in a and t in b else np.nan
        rows.append(r); prev = d
    Bk = pd.DataFrame(rows); Bk = Bk[Bk.n > 0]
    # merge consecutive single-day poller blocks into the daily table instead
    Bk.to_csv(SN / "blocks.csv", index=False)
    coarse = Bk[Bk.n > 1]
    pd.set_option("display.width", 250); print(coarse.round(1).to_string(index=False))
    print("\nCoarse 10-30..: total k per team, per-day avg, beta per block to full_buy (pnl_k ~ full_buy_k)")
    for ab in list(LEAD.values()) + ["us"]:
        c = Bk[ab + "_k"]; m = c.notna()
        bb, tt, n = beta(c[m] / Bk.n[m], Bk.full_buy_k[m] / Bk.n[m])
        print(f"  {ab:9s} days {Bk.n[m].sum():3d} total {c[m].sum():8.0f}k  /day {c[m].sum()/Bk.n[m].sum():6.2f}k  beta_fb {bb:+.3f} (t {tt:+.1f}, blocks {n})")
    if len(D) >= 5:
        Dd = D.join(B, how="inner"); print(f"\nDaily from poller: n {len(Dd)} days {Dd.index.min()}..{Dd.index.max()}")
        for t, ab in {**LEAD, US: "us"}.items():
            if t not in Dd: continue
            b1, t1, n = beta(Dd[t], Dd.full_buy); b2, t2, _ = beta(Dd[t], Dd.hourly_bias)
            print(f"  {ab:9s} n {n:3d} mean {Dd[t].mean()/1e3:6.2f}k t {Dd[t].mean()/Dd[t].std()*np.sqrt(len(Dd)):+.2f}  beta_fb {b1:+.3f} (t {t1:+.1f})  beta_hb {b2:+.3f} (t {t2:+.1f})")
        Dd.to_csv(SN / "daily.csv")
