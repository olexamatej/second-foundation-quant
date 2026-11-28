"""H3 summary tables from out/h_*.parquet and out/live.parquet."""
from pathlib import Path
import numpy as np, pandas as pd

O = Path(__file__).parent / "out"
BAD = ["2025-01-25", "2025-01-28", "2025-02-11", "2025-02-28", "2025-03-05", "2025-03-15", "2025-03-16", "2025-03-26"]
VARS = ["h_half", "h_zero", "h_drop", "d_half", "d_zero", "d_drop"]


def tstat(x):
    return x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else 0.0


def table(R, label, sub=None):
    out = []
    for (bk, mw), g in R.groupby(["book", "mw"]):
        P = g.groupby(["day", "variant"])["pnl"].sum().unstack()
        if sub is not None:
            P = P[sub(P.index)]
        days = pd.to_datetime(P.index)
        for v in VARS:
            dd = P[v] - P["base"]
            mam = (days >= "2024-03-01") & (days < "2024-06-01") if label == "hist" else np.zeros(len(P), bool)
            out.append({"set": label, "book": bk, "mw": mw, "variant": v, "n": len(P), "base_k": P["base"].sum() / 1e3,
                        "d_k": dd.sum() / 1e3, "t": tstat(dd), "MAM_d_k": dd[mam].sum() / 1e3 if mam.any() else np.nan,
                        "MAM_t": tstat(dd[mam]) if mam.any() else np.nan, "worst_base_k": P["base"].min() / 1e3,
                        "worst_v_k": P[v].min() / 1e3, "flag_days%": 100 * (dd != 0).mean()})
    return pd.DataFrame(out)


pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
H = pd.concat([pd.read_parquet(p) for p in sorted(O.glob("h_*.parquet"))])
print("HIST days", H.day.nunique())
print(table(H, "hist").round(2).to_string(index=False))
L = pd.read_parquet(O / "live.parquet")
print("LIVE days", L.day.nunique())
for lab, sub in (("live_all", None), ("live_JanFeb", lambda i: i < "2025-03"), ("live_Mar", lambda i: i >= "2025-03")):
    print(lab); print(table(L, lab, sub).drop(columns=["MAM_d_k", "MAM_t"]).round(2).to_string(index=False))
# bad days
print("bad days present:", sorted(set(BAD) & set(L.day)))
for (bk, mw), g in L.groupby(["book", "mw"]):
    P = g.groupby(["day", "variant"])["pnl"].sum().unstack()
    d1 = g.groupby("day")[["dd"]].first()
    hf = g[g.variant == "base"].groupby("day")["hd"].mean()
    bad = P.index.isin(BAD)
    print(f"\n{bk} {mw}: bad base {P.loc[bad,'base'].sum()/1e3:.1f}k; day-flag on bad: {d1.loc[bad,'dd'].sum()}/{bad.sum()}; "
          f"mean hourly-flag share bad {hf[bad].mean():.2f} vs other {hf[~bad].mean():.2f}")
    for v in VARS:
        dd = P[v] - P["base"]
        print(f"  {v}: saves on bad {dd[bad].sum()/1e3:+.1f}k, other days {dd[~bad].sum()/1e3:+.1f}k")
# daily flag table live
g = L[(L.variant == "base") & (L.book == "rs") & (L.mw == 180)]
dl = g.groupby("day").agg(spread=("spread", "mean"), s2=("s2", "mean"), ov=("ov", "first"), dd=("dd", "first"),
                          hd=("hd", "mean"), pnl=("pnl", "sum"))
dl["bad"] = dl.index.isin(BAD)
print(dl.round(2).to_string())
