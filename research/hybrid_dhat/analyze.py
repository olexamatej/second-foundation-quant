"""Usage: python analyze.py out.parquet outdir  (run on the VM)"""
import sys, numpy as np, pandas as pd
d = pd.read_parquet(sys.argv[1]); outd = sys.argv[2]
KS = [0.0087, 0.02, 0.028, 0.066]
def nw_t(x, L=7):
    x = np.asarray(x, float); n = len(x); u = x - x.mean()
    v = u @ u / n
    for l in range(1, L + 1):
        v += 2 * (1 - l / (L + 1)) * (u[l:] @ u[:-l]) / n
    return x.mean() / np.sqrt(v / n)
d["fill"] = d.filled.fillna(0.0)
d["gross"] = d.side * d.fill * (d.real - d.new_da.fillna(d.da))
rows, fr = [], []
for (curve, S, cap), g in d.groupby(["curve", "S", "cap"]):
    for K in KS:
        g = g.assign(pnl=g.gross - K * g.fill ** 2)
        daily = g.groupby(["day", "D"]).pnl.sum().unstack("D").sort_index()
        mon = pd.to_datetime(daily.index).to_period("M")
        for D in daily.columns:
            rows.append(dict(curve=curve, S=S, cap=cap, K=K, cmp=D, kind="level", eur_day=daily[D].mean()))
        for new, base in (("b", "a"), ("c", "a"), ("b", "a2"), ("c", "a2"), ("c", "b")):
            x = daily[new] - daily[base]
            top5 = x.sort_values(ascending=False).iloc[5:]
            mm = x.groupby(mon).mean()
            rows.append(dict(curve=curve, S=S, cap=cap, K=K, cmp=f"{new}-{base}", kind="delta", eur_day=x.mean(), t_nw=nw_t(x.values),
                             months_pos=int((mm > 0).sum()), months_neg=int((mm < 0).sum()), drop_top5=top5.mean(),
                             days_pos=int((x > 0).sum()), days=len(x)))
    for D, h in g.groupby("D"):
        fr.append(dict(curve=curve, S=S, cap=cap, D=D, fill_rate_mw=h.fill.sum() / h.q.sum(), hours_any_fill=(h.fill > 0).sum() / max((h.q > 0).sum(), 1),
                       hours_ordered=(h.q > 0).sum(), avg_ordered_mw=h.q[h.q > 0].mean(), avg_filled_mw_when_ordered=h.fill[h.q > 0].mean(),
                       avg_da_move=(h.new_da - h.base_p)[h.q > 0].mean()))
R = pd.DataFrame(rows); F = pd.DataFrame(fr)
R.to_csv(f"{outd}/results.csv", index=False); F.to_csv(f"{outd}/fill_rates.csv", index=False)
x = d[(d.curve == "clean") & (d.D == "a") & (d.S == "final") & (d.cap == 60)]
print("own-removal residual |reinsert-at-DA price - DA| (EUR):", (x.chk_p - x.da).abs().describe().round(3).to_dict())
print("base clearing vs DA |.|:", (x.base_p - x.da).abs().describe().round(3).to_dict(), "hours own net != 0:", round((x.own_net != 0).mean(), 3))
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
print(R[(R.kind == "level")].pivot_table(index=["curve", "S", "cap", "K"], columns="cmp", values="eur_day").round(0))
print(R[R.kind == "delta"].round(2).to_string())
print(F.round(3).to_string())
