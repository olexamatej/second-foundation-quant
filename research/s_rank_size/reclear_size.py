"""PREREG.md configs, exact curve re-clear as a market-order increment over the logged live net (rhat_mm_verify harness).
Usage: .venv/bin/python -I research/s_rank_size/reclear_size.py"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
OUT = Path(__file__).parent
THR = -34951.016939045505


def hourly():
    fs = ["/tmp/sfk/full_r2.csv", "/tmp/sfk/full_r3.csv", "/tmp/sfk/r3_tail.csv"]
    cols = ["delivery_utc", "forecasts.wind.forecasters_mw", "team.pnl_eur"]
    df = pd.concat([pd.read_csv(f, usecols=cols) for f in fs], ignore_index=True)
    df["t"] = pd.to_datetime(df.delivery_utc, utc=True)
    df = df.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    df["day"] = df.t.dt.strftime("%Y-%m-%d"); df["h"] = df.t.dt.hour
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    df["wm"] = W.mean(1)
    w0 = df[df.h == 0].set_index("day").wm
    w23 = df[df.h == 23].copy(); w23["nd"] = (w23.t + pd.Timedelta(hours=1)).dt.strftime("%Y-%m-%d"); w23 = w23.set_index("nd").wm
    z = ((w0 - w23).dropna() - 300) / 2300
    zl = np.nan_to_num(df.day.map(z).values.astype(float))
    h = df.h.values; night = h < 6; w = np.where(h < 12, 1.0, np.where(h < 18, 0.5, 0.0))
    df["jump"] = np.where(night, 40 * zl, 80 * zl * w)
    c2 = pd.read_parquet(ROOT / "research/s_c2_reclear/legs.parquet")[["t", "C2_12"]]
    df = df.merge(c2, on="t", how="left"); df["C2_12"] = df.C2_12.fillna(0.0)
    # guard trigger: D-2 calendar-day team pnl
    dp = df.groupby("day")["team.pnl_eur"].sum(min_count=20)
    dp = dp.reindex(pd.date_range(dp.index.min(), dp.index.max()).strftime("%Y-%m-%d"))
    df["pnl_d2"] = df.day.map(dp.shift(2)).astype(float)
    return df, dp


if __name__ == "__main__":
    df, dp = hourly(); df.drop(columns=["forecasters" if False else "forecasts.wind.forecasters_mw"]).to_parquet(OUT / "hourly.parquet")
    F = df.set_index("t"); books, nets = rc.own_books(); cf = rc.curves()
    mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
    rows = []
    for day, f in sorted(cf.items()):
        if day not in books or day < "2026-04-01": continue
        cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
        for pr in json.loads(Path(f).read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t not in F.index: continue
            r = F.loc[t]
            pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
            live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
            Sb, Db = rc.strip(pp, S, D, live)
            rec = dict(day=day, h=t.hour, q_own=q_own, cap=cap, pnl_d2=r.pnl_d2)
            q, cp = rc.reclear(pp, Sb, Db, live); rec["OWN|q"], rec["OWN|cp"] = q, cp
            leg = sc * (r.jump + r.C2_12)
            trig = np.isfinite(r.pnl_d2) and r.pnl_d2 <= THR * (cap / 180.0)
            tg = {"G125": 1.25 * q_own, "G150": 1.5 * q_own, "GUARD": 0.75 * q_own if trig else q_own,
                  "L25": q_own + 0.25 * leg, "L50": q_own + 0.5 * leg}
            for k, v in tg.items():
                inc = float(np.clip(v, -cap, cap) - q_own); rec[k + "|leg"] = inc
                rec[k + "|q"], rec[k + "|cp"] = (q, cp) if abs(inc) < 0.1 else rc.reclear(pp, Sb, Db, live + mkt(inc))
            rows.append(rec)
    R = pd.DataFrame(rows); R.to_parquet(OUT / "reclear.parquet")
    print("rows", len(R), R.day.min(), R.day.max(), "selfcheck", (abs(R["OWN|q"] - R.q_own) < 0.5).mean().round(4))
