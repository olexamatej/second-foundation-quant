"""Task 3/4: pre-registered midday fixes (prereg.md) as increments over live net, linear proxy (all days)."""
import numpy as np, pandas as pd, sys
d = pd.read_parquet("/tmp/sfk_solar_frame.parquet"); d = d[d.s.notna()].copy()
mid = d.h.between(8, 15).values
sunny = (d.sol_q90_21 > 18000).values; vol = (d.se_vol_21 > 3.0).values
sh14, sh7 = d.sh14.fillna(0).values, d.sh7.fillna(0).values
q0 = d.q0.values
def dq(cfg):
    if cfg == "A": return np.where(mid & sunny, -0.5 * q0, 0.0)
    if cfg == "B": return np.where(mid & vol, -0.5 * 2 * sh14, 0.0)
    if cfg == "C": return np.where(mid & sunny, 2 * (sh7 - sh14), 0.0)
def proxy(cfg, K):
    y = d.s.values + K * q0                      # spread without our own impact
    q1 = np.clip(q0 + dq(cfg), -d.cap.values, d.cap.values)
    v = q1 * y - K * q1**2 - (q0 * y - K * q0**2)
    return pd.Series(v).groupby(d.day.values).sum()
base = d.groupby("day").pnl.sum()
def st(v):
    v = v.dropna(); n = len(v)
    if n < 3: return "n/a"
    t = v.mean() / (v.std() / np.sqrt(n)) if v.std() > 0 else 0
    ex5 = v.drop(v.abs().nlargest(5).index).mean()   # ex-top-5 by |Δ|
    return f"n{n:3d} {v.mean()/1e3:+6.2f}k t{t:+5.2f} ex5 {ex5/1e3:+5.2f}k"
P = [("R2 60MW", "2025-07-31", "2026-11-23"), ("R3 180MW", "2026-11-23", "9999"), ("R3 sunny 27-04..09", "2027-04-01", "2027-10-01"),
     ("Feb-Apr 2027", "2027-02-01", "2027-05-01"), ("Feb-Mar 2028", "2028-02-01", "2028-04-01")]
days = sorted(d.day.unique()); new60 = days[-60]
P.append(("newest 60", new60, "9999"))
if __name__ == "__main__":
    for K in (0.0195, 0.03):
      print(f"\n===== linear proxy K={K}")
      for cfg in "ABC":
          v = proxy(cfg, K)
          act = (dq(cfg) != 0); print(f"-- {cfg}: active hours {act.mean():.1%}")
          for lab, a, b in P:
              x = v[(v.index >= a) & (v.index < b)]; bb = base.reindex(x.index)
              nb = bb + x
              print(f"   {lab:20s} {st(x)} | sd {bb.std()/1e3:5.1f}->{nb.std()/1e3:5.1f}k  worst {bb.min()/1e3:6.1f}->{nb.min()/1e3:6.1f}k  p5 {bb.quantile(.05)/1e3:6.1f}->{nb.quantile(.05)/1e3:6.1f}")
          mo = v.groupby(v.index.str[:7]).mean()
          print("   months +/-: R2 %d/%d  R3 %d/%d" % ((mo[mo.index < "2026-11"] > 0).sum(), (mo[mo.index < "2026-11"] < 0).sum(),
                                                     (mo[mo.index >= "2026-12"] > 0).sum(), (mo[mo.index >= "2026-12"] < 0).sum()))
          # combined z (R2, R3 eras)
          z = [x.mean() / (x.std() / np.sqrt(len(x))) for x in (v[v.index < "2026-11-23"], v[v.index >= "2026-11-23"])]
          print(f"   combined z (Stouffer R2,R3) {sum(z)/np.sqrt(2):+.2f}")
