"""Build the per-hour panel (features + drift + gate-legal trailing skill + outcome) and the reliability table.

Ŝ' = Ŝ_v2r + v2rb drift shift on its own Ŝ history (K 0.5, hl 10, min 5, cap 15) + thermal (live only), as sf_r3/eval.py.
Outcome: spread; proxy pnl/h at the live size q = sgn·min(60, |Ŝ'|/0.039): q·spread − 0.02q².
Trailing skill (gate-legal: only days ≤ D−2): sign hit and mean edge sgn(Ŝ')·spread over last 7/14/28 days,
plus same hour-block hit over last 28 days. -> /tmp/sfcs/panel.parquet, prints the table.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
from bot import _v2rb_core as cb, backtest as bk
import livedata as ld

BLOCK = lambda h: np.select([h < 6, h < 10, h < 16, h < 20], ["00-05", "06-09", "10-15", "16-19"], "20-23")


def drift(S, spdf):
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in sorted(S.index.floor("D").unique())}
    return pd.Series(S.index.floor("D").map(sh).to_numpy(), index=S.index)


def build(X, sp, src):
    spdf = sp.rename("spread").rename_axis("delivery_utc").reset_index()
    X = X[~X.index.duplicated()].copy()
    X["drift"] = drift(X.on, spdf)
    X["S"] = X.on + X.drift + X.th
    X["spread"] = sp.reindex(X.index)
    X["src"] = src
    X["day"] = X.index.floor("D"); X["hour"] = X.index.hour; X["block"] = BLOCK(X.hour.to_numpy())
    X["wkend"] = X.index.dayofweek >= 5
    q = np.sign(X.S) * np.minimum(60, X.S.abs() / 0.039)
    X["q"] = q; X["pnl"] = q * X.spread - 0.02 * q * q
    X["hit"] = (np.sign(X.S) == np.sign(X.spread)).astype(float).where(X.spread.notna())
    X["edge"] = np.sign(X.S) * X.spread
    # trailing skill, days <= D-2
    dd = X.groupby("day").agg(hit=("hit", "mean"), edge=("edge", "mean"), n=("hit", "count"))
    dd = dd[dd.n >= 20]
    days = X.day.unique()
    for k in (7, 14, 28):
        for c in ("hit", "edge"):
            v = {d: dd[(dd.index <= d - pd.Timedelta(days=2)) & (dd.index > d - pd.Timedelta(days=2 + k))][c].mean() for d in days}
            X[f"tr{c}{k}"] = X.day.map(v)
    bh = X.groupby(["day", "block"]).hit.mean().unstack()
    trb = {}
    for d in days:
        w = bh[(bh.index <= d - pd.Timedelta(days=2)) & (bh.index > d - pd.Timedelta(days=30))]
        trb[d] = w.mean()
    X["trblk28"] = [trb[d].get(b, np.nan) for d, b in zip(X.day, X.block)]
    sv = X.groupby("day").spread.std()
    X["vol14"] = X.day.map({d: sv[(sv.index <= d - pd.Timedelta(days=2)) & (sv.index > d - pd.Timedelta(days=16))].mean() for d in days})
    # derived reliability features
    sg = np.sign(X.S)
    X["absS"] = X.S.abs()
    for c in ("sstr", "rest", "ov", "drift"):
        X[f"ag_{c}"] = (np.sign(X[c]) == sg).astype(float)
    X["frac_str"] = X.sstr * sg / X.S.abs().clip(lower=1)  # share of Ŝ' pushed by the structural part
    X["disp"] = X.solar_disp + X.wind_disp + X.load_disp
    X["rev"] = X.solar_rev.abs() + X.wind_rev.abs() + X.load_rev.abs()
    X["coh"] = X.day.map(X.groupby("day").S.sum().abs() / X.groupby("day").S.apply(lambda s: s.abs().sum()))
    return X


def win(i):
    t = lambda a: pd.Timestamp(a, tz="UTC")
    return np.select([i < t("2025-01-01"), i < t("2025-04-01"), i < t("2025-07-31"), i < t("2025-11-01")],
                     ["hist", "L1 25-01..03", "L2 25-04..07-30", "L3 25-07-31..10-31"], "L4 25-11-01..")


if __name__ == "__main__":
    lsp = ld.live_spreads().set_index("delivery_utc").spread
    prices = bk.load_prices(bk.newest_archive(bk.DEFAULT_HISTORY))
    hsp = prices.set_index("delivery_utc").spread.dropna()
    P = pd.concat([build(pd.read_parquet("/tmp/sfcs/arch.parquet"), hsp, "hist"),
                   build(pd.read_parquet("/tmp/sfcs/live.parquet"), lsp, "live")])
    P = P[P.spread.notna()]
    full = P.groupby("day").spread.count(); P = P[P.day.isin(full[full == 24].index)]
    P["win"] = win(P.index)
    P.to_parquet("/tmp/sfcs/panel.parquet")
    print("rows", len(P), "days", P.day.nunique(), P.groupby("win").day.nunique().to_dict())
    print("sign hit / corr(S,spread) / mean pnl €/h / mean |q| by window:")
    print(P.groupby("win").apply(lambda g: pd.Series({"hit": g.hit.mean(), "corr": np.corrcoef(g.S, g.spread)[0, 1],
          "pnl/h": g.pnl.mean(), "|q|": g.q.abs().mean(), "capbind": (g.q.abs() >= 60).mean()})).round(3).to_string())
    feats = ["absS", "ag_sstr", "ag_rest", "ag_ov", "ag_drift", "frac_str", "disp", "wind_disp", "rev", "rl", "tight",
             "block", "wkend", "trhit7", "trhit14", "tredge14", "trhit28", "trblk28", "vol14", "coh"]
    G = {"hist": P.win == "hist", "L12": P.win.str.match("L[12]"), "L34": P.win.str.match("L[34]")}
    rows = []
    for f in feats:
        x = P[f]
        if x.dtype == object or x.nunique() <= 5:
            b = x.astype(str)
        else:
            edges = np.unique(np.nanquantile(x[G["hist"] | G["L12"]], [0, .2, .4, .6, .8, 1]))
            b = pd.cut(x, edges, include_lowest=True).astype(str)
        for lv in sorted(b.dropna().unique()):
            r = {"feature": f, "bin": lv}
            for g, sel in G.items():
                s = sel & (b == lv)
                r[f"{g} n"] = int(s.sum()); r[f"{g} hit"] = P.hit[s].mean(); r[f"{g} €/h"] = P.pnl[s].mean()
            rows.append(r)
    T = pd.DataFrame(rows)
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
    T.to_csv(Path(__file__).with_name("reliability.csv"), index=False)
    print("\nReliability table (bins: quintiles on hist+L12; hit = sign hit; €/h = proxy pnl per hour at live q):")
    print(T.round(3).to_string(index=False))
