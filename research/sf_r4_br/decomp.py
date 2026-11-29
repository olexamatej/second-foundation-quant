"""Ŝ skill on the crowd-cleaned target fund = spread + K·net (K = 0.029 €/MW measured in teams.py), and decomposition of
edge = sign(Ŝ)·spread = sign(Ŝ)·fund − K·sign(Ŝ)·net, by phase and |Ŝ| bucket. Net = all teams' decoded DA position."""
import numpy as np, pandas as pd
K = 0.029
s = pd.read_parquet("../../data/shat_full.parquet").dropna(subset=["spread"]).set_index("delivery_utc")
cr = pd.read_parquet("../sf_r4_cr/out/hours.parquet")
cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
res = pd.read_parquet("out/res.parquet")
d = s.join(cr[["net", "ours", "crowd"]], how="inner").join(res)
d["fund"] = d.spread + K * d.net
d["ph"] = np.select([d.index < "2025-07-01", d.index < "2025-07-31", d.index < "2025-11-01", d.index < "2026-01-26"], ["20MW May16-Jun", "20MW Jul", "60a", "60b"], "H13")
d["m"] = d.index.strftime("%Y-%m")
def st(x, y):
    b = np.cov(x, y)[0, 1] / x.var(); return b, np.corrcoef(x, y)[0, 1]
rows = []
for ph, g in d.groupby("ph"):
    a = g.s_final.abs(); sg = np.sign(g.s_final)
    r = dict(ph=ph, n=len(g), net_mean=g.net.mean(), net_sd=g.net.std(), corr_net_S=np.corrcoef(g.net, g.s_final)[0, 1],
             b_spread=st(g.s_final, g.spread)[0], c_spread=st(g.s_final, g.spread)[1], b_fund=st(g.s_final, g.fund)[0], c_fund=st(g.s_final, g.fund)[1],
             c_v2_fund=st(g.s_v2, g.fund)[1])
    for lo, hi in [(0, 10), (10, 25), (25, 999)]:
        m = (a >= lo) & (a < hi)
        r[f"edge{lo}"] = (sg * g.spread)[m].mean(); r[f"fundE{lo}"] = (sg * g.fund)[m].mean(); r[f"crowdE{lo}"] = (-K * sg * g.net)[m].mean()
    rows.append(r)
print(pd.DataFrame(rows).round(3).to_string(index=False))
print("\nmonthly: corr(Ŝ,spread), corr(Ŝ,fund), mean net, sd net, corr(net,Ŝ), hit spread, hit fund")
for m, g in d.groupby("m"):
    print(m, len(g), round(np.corrcoef(g.s_final, g.spread)[0, 1], 3), round(np.corrcoef(g.s_final, g.fund)[0, 1], 3), round(g.net.mean()), round(g.net.std()),
          round(np.corrcoef(g.net, g.s_final)[0, 1], 2), round((np.sign(g.s_final) == np.sign(g.spread)).mean(), 3), round((np.sign(g.s_final) == np.sign(g.fund)).mean(), 3))
# Jan-Jun 2025 skill (no net data before 05-16; residual-based: is the July break visible in fund-skill?)
d.to_parquet("out/decomp.parquet")
