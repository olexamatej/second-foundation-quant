"""Spread decomposition (krejzac dashboard driver components) by block x month in r3: is the field's loss
forecast error (wind/solar/load/thermal) or residual (= DA price pressure from team orders + model error)?
Also corr of month field block net (from crowdtax OLS) with block residual.  -> out_components.txt"""
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from load import load, US, DAYS; import feats as F
S, Q0, P, M = load(); r3 = M.index[M.cap == 180]
rows = []
for d in r3:
    js = json.loads((DAYS / f"{d}.json").read_text())
    for h in js["hours"]:
        c = h.get("spread_components_eur_mwh") or {}
        rows.append(dict(day=d, h=h["hour_utc"], s=h["spread_eur_mwh"], **{k: c.get(k, np.nan) for k in ("wind", "solar", "load", "thermal", "residual")}))
H = pd.DataFrame(rows); H["m"] = H.day.str[:7]
H["blk"] = H.h.map({h: b for b, hs in F.BLK.items() for h in hs})
fld = P.drop(columns=US).sum(axis=1)
fb = F.build(S, S.index, with_fc=False); BK = [k for k in fb if k.startswith("blk_")]
XB = F.X(S, S.index, {k: fb[k] for k in BK + ["mom7"]})
out = []
def p(*a): out.append(" ".join(str(x) for x in a))
p("== block x month: spread = wind+solar+load+thermal+residual (EUR/MWh), with field net MW (month OLS)")
cells = []
for m in sorted(H.m.unique()):
    d = r3[r3.str[:7] == m]; be, _, _ = F.ols(XB.loc[d], fld.loc[d].values)
    for i, b in enumerate(BK):
        g = H[(H.m == m) & (H.blk == b[4:])]
        cells.append(dict(m=m, blk=b[4:], net=be[i], **g[["s", "wind", "solar", "load", "thermal", "residual"]].mean().to_dict()))
C = pd.DataFrame(cells)
for b in [k[4:] for k in BK]:
    p(f"\n{b}")
    for r in C[C.blk == b].itertuples():
        p(f"  {r.m} spread {r.s:+6.1f} | wind {r.wind:+6.1f} solar {r.solar:+6.1f} load {r.load:+6.1f} therm {r.thermal:+5.1f} resid {r.residual:+6.1f} | field net {r.net:+6.0f} MW")
c = np.corrcoef(C.net, C.residual)[0, 1]; sl = np.polyfit(C.net, C.residual, 1)[0]
p(f"\nacross 40 block-months: corr(field net, residual) {c:+.2f}, slope {sl*100:+.2f} EUR/MWh per 100 MW; corr(field net, spread) {np.corrcoef(C.net, C.s)[0,1]:+.2f}; corr(net, forecast-error part) {np.corrcoef(C.net, C.s - C.residual)[0,1]:+.2f}")
open(__file__.rsplit("/", 1)[0] + "/out_components.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out))
