"""Walk-forward recipe vs live vs production replay on settled R3 days (VM). Usage: score.py <inputs> <out_dir> [first_r3_day]"""
import sys, pickle, json
from pathlib import Path
from multiprocessing import Pool
import numpy as np, pandas as pd

inputs, out = Path(sys.argv[1]), Path(sys.argv[2])
R3_FIRST = pd.Timestamp(sys.argv[3] if len(sys.argv) > 3 else "2026-11-23", tz="UTC")
panel_path = inputs.parent / "all-r3-out" / "all_r3_panel.parquet"
W = {"solar": [0.366, 0.069, 0.377, 0.188], "wind": [0.664, 0.212, 0.054, 0.07], "load": [0.25] * 4}
KS = (0.0087, 0.02, 0.028, 0.066)

P = pd.read_parquet(panel_path)
pr = pd.read_parquet(out / "prod.parquet")
pr["delivery_utc"] = pd.to_datetime(pr["delivery_utc"], utc=True)
pr = pr.set_index("delivery_utc").sort_index()
df = P.join(pr[["e_solar", "e_wind", "e_load", "e_thermal", "s_final", "dbias", "d_hat", "book_hit"]], how="inner")
for t in W:
    df[f"{t}_da"] = sum(w * df[f"{t}_forecaster_{i+1}"] for i, w in enumerate(W[t]))
df["spread"] = df["settlement"] - df["da"]
df["rS"] = (df["solar_mw"] - df["solar_da"]) / 1e3
df["rW"] = (df["wind_mw"] - df["wind_da"]) / 1e3
df["rD"] = (df["demand_mw"] - df["load_da"]) / 1e3
df["rT"] = np.minimum(df["thermal_available_mw"] - df["thermal_announced_mw"], 0) / 1e3
df["day"] = df.index.normalize()
E = ["e_solar", "e_wind", "e_load", "e_thermal"]; R = ["rS", "rW", "rD", "rT"]
days = pd.DatetimeIndex(sorted(df["day"].unique()))
ok = df[E + R + ["spread"]].notna().all(axis=1)
first_eval = pd.Timestamp("2025-09-01", tz="UTC")
# walk-forward c (refit every 30 days) and S
c_by_day, S = {}, pd.Series(np.nan, index=df.index)
c_cur, next_refit = None, first_eval
for d in days[days >= first_eval]:
    if c_cur is None or d >= next_refit:
        tr = df[(df["day"] <= d - pd.Timedelta(days=2)) & ok]
        X = np.column_stack([np.ones(len(tr)), tr[R].to_numpy()])
        c_cur = np.linalg.lstsq(X, tr["spread"].to_numpy(), rcond=None)[0][1:]
        next_refit = d + pd.Timedelta(days=30)
    c_by_day[d] = c_cur
    m = df["day"] == d
    S[m] = df.loc[m, E].to_numpy() @ c_cur
df["S"] = S
# beta/K per day
beta, K_day = {}, {}
for d in days[days >= first_eval]:
    tr = df[(df["day"] <= d - pd.Timedelta(days=2)) & ok & df["S"].notna()]
    if tr["day"].nunique() < 30:
        b = 1.0
    else:
        b = float((tr["S"] * tr["spread"]).sum() / (tr["S"] ** 2).sum())
    b = min(1.0, max(0.2, b)); beta[d] = b; K_day[d] = 0.085 / b
json.dump({"c": {str(k.date()): list(map(float, v)) for k, v in c_by_day.items() if k.day % 5 == 0},
           "beta": {str(k.date()): v for k, v in beta.items() if k >= R3_FIRST and k.day % 10 == 0}}, open(out / "coefs.json", "w"))

from bot import strategy_v2 as v2, strategy_v2rs
prod_orders = pickle.load(open(out / "prod.parquet.orders.pkl", "rb"))

def recipe_orders(d):
    sub = df[df["day"] == d]
    v2.K_REAL = K_day[d]
    try:
        o = []
        for t, r in sub.iterrows():
            s = float(r["S"]); dc = float(r["d_hat"] + r["dbias"])
            if not np.isfinite(s) or not np.isfinite(dc): continue
            side = "buy" if s > 0 else "sell"
            for sd, price, vol in strategy_v2rs.ladder(s, dc, 180.0, 10, -500.0, 1200.0):
                o.append({"delivery_utc": t, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
        return o
    finally:
        v2.K_REAL = 0.0195

def norm(orders):
    return [{"delivery_utc": pd.Timestamp(o["delivery_utc"]).tz_convert("UTC"), "side": o["side"],
             "price_eur_mwh": float(o["price_eur_mwh"]), "volume_mw": float(o["volume_mw"])} for o in orders]

def work(a):
    d, rec, prod = a
    from research.grid_model import trading, panel
    from research.grid_model.execution import reclear_hour, validate_hour
    raw = trading._read(inputs / "official" / f"{d.date()}.json.gz")
    feeds = inputs / "feeds"
    orders, round_pnl, src = trading._final_book(raw, feeds, d)
    products = pd.date_range(d, periods=24, freq="h")
    hourly, act_mwh, act_pnl = trading._hourly_receipts(orders, products)
    curves = panel.curves_for_day(feeds, d)
    sub = df[df["day"] == d]
    da0, st = sub["da"].to_numpy(), sub["settlement"].to_numpy()
    rows = []
    for h in range(24):
        t = products[h]
        old = [{"side": o["side"], "price_eur_mwh": o["price_eur_mwh"], "volume_mw": o["volume_mw"]} for o in hourly[h]]
        r = dict(day=str(d.date()), hour=h, da0=da0[h], settle=st[h], act_mwh=act_mwh[h], act_pnl=act_pnl[h])
        try:
            v = validate_hour(curves[h], hourly[h], da0[h]); r["parity"] = bool(v["price_ok"] and v["fills_ok"])
        except Exception:
            r["parity"] = False
        for name, book in (("live", old), ("prod", [o for o in prod if pd.Timestamp(o["delivery_utc"]) == t]),
                           ("rec", [o for o in rec if pd.Timestamp(o["delivery_utc"]) == t])):
            if not book:
                r[f"{name}_da"], r[f"{name}_f"] = da0[h], 0.0
            else:
                try:
                    r[f"{name}_da"], r[f"{name}_f"] = reclear_hour(curves[h], old, book)
                except Exception as e:
                    r[f"{name}_da"], r[f"{name}_f"] = np.nan, np.nan
        rows.append(r)
    return rows

if __name__ == "__main__":
    ev = [d for d in days if d >= R3_FIRST]
    args = [(d, norm(recipe_orders(d)), norm(prod_orders[str(d.date())])) for d in ev]
    with Pool(8) as p:
        res = p.map(work, args, chunksize=2)
    pd.DataFrame([r for rr in res for r in rr]).to_parquet(out / "hourly.parquet")
    df[df["day"] >= R3_FIRST][["S", "s_final", "spread"]].to_parquet(out / "signals.parquet")
    print("done", len(ev))
