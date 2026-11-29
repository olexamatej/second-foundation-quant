"""v2 summary table (K 0.0195 proxy, k 0.02 re-clear). Tier A: hist t>=2, live not worse, ex5>0. Tier B: z>=2.
  .venv/bin/python -I research/sell_regime/summary2.py > research/sell_regime/out_summary2.txt"""
import numpy as np, pandas as pd
P = pd.read_csv("/tmp/sell_regime2/proxy2.csv"); P = P[P.K == 0.0195].set_index(["cand", "per"])
R = pd.read_csv("/tmp/sell_regime2/reclear2.csv"); R = R[R.k == 0.02].set_index(["cand", "win"])
print(f"{'cand':10s} {'hist d':>7s} {'t':>5s} | {'R3pr d':>7s} {'t':>5s} {'ex5':>6s} | {'OOS pr':>7s} {'UNSEEN':>7s} {'t':>5s} |"
      f" {'rc d':>6s} {'t':>5s} {'ex5':>6s} {'rcOOS':>6s} | {'z_pr':>5s} {'z_rc':>5s}")
for c in sorted({i[0] for i in P.index}):
    h = P.loc[(c, "HIST arch+r1+r2")]; l = P.loc[(c, "R3 all (live book)")]
    o = P.loc[(c, "R3 OOS 07-01..12-10")]; u = P.loc[(c, "R3 UNSEEN 09-15..12-10")]
    a = R.loc[(c, "04-05..09-14 (all)")]; ro = R.loc[(c, "OOS 07-01..09-14")]
    zp = (h.t + l.t) / np.sqrt(2); zr = (h.t + a.t) / np.sqrt(2)
    print(f"{c:10s} {h['mean']:+7.0f} {h.t:+5.2f} | {l['mean']:+7.0f} {l.t:+5.2f} {l.ex5:+6.0f} | {o['mean']:+7.0f} {u['mean']:+7.0f}"
          f" {u.t:+5.2f} | {a['mean']:+6.0f} {a.t:+5.2f} {a.ex5:+6.0f} {ro['mean']:+6.0f} | {zp:+5.2f} {zr:+5.2f}")
