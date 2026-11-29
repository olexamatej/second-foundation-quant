"""E. live-all t for candidates; leader PnL explained by templates (OLS share)."""
import numpy as np, pandas as pd, os, sys, io, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
with contextlib.redirect_stdout(io.StringIO()):
    import overlay as O
d = O.d
def T(s):
    s = s.dropna(); return s.mean() / s.std(ddof=1) * np.sqrt(len(s))
print('live-all (r1+r2+r3) and hist, M=cap/6, K=0.0195')
for c in ['da_dev_lin', 'da_dev_sign', 'da_chg_lin', 'da_chg_sign', 'mom7_lin', 'mom30_sign', 'static_short', 'seas_mon_lin']:
    r = O.run(c, O.C[c]); lv = r[r.era != 'hist'].dp; h = r[r.era == 'hist'].dp
    z = (T(h) + T(r[r.era == 'r3/180'].dp)) / np.sqrt(2)
    print(f'{c:14s} hist t {T(h):5.2f}  live-all mean {lv.mean():7.0f} t {T(lv):5.2f} ex5 t {T(lv.sort_values().iloc[:-5]):5.2f}  r2+r3 t {T(r[r.era.isin(["r2/60","r3/180"])].dp):5.2f}  z(hist,r3) {z:4.2f}')
print('\nleader PnL explained by templates (pnl = a + b*template), r3/180; part = b*sum(template) k')
t = pd.read_parquet(f'{O.D}/teams.parquet'); dd = pd.read_parquet(f'{O.D}/days.parquet').set_index('day')
days = dd.index[dd.cap == 180]
tm = {'short': -dd.full_buy, 'sign_fb(oracle dir)': dd.full_buy.abs(), 'mom7': np.sign(d.mom7.reindex(dd.index)) * dd.full_buy,
      'mom30': np.sign(d.mom30.reindex(dd.index)) * dd.full_buy, 'da_dev': np.sign(d.da_dev.reindex(dd.index)) * dd.full_buy}
rows = []
for team in ['Mixstars', 'Shift Happens', 'Meow', 'qs595', 'Pastikari', 'Els Quantre Fantàstics', 'fritezovane opice', 'Gaians', 'bahnaci.cz']:
    g = t[t.team == team].set_index('day').pnl.reindex(days); r = dict(team=team, pnl_k=g.sum() / 1e3)
    for k, v in tm.items():
        v = v.reindex(days); X = np.column_stack([np.ones(len(v)), v]); b, *_ = np.linalg.lstsq(X, g.values, rcond=None)
        res = g.values - X @ b; se = np.sqrt(res @ res / (len(v) - 2) / ((v - v.mean()) ** 2).sum())
        r[k + '_b'] = b[1]; r[k + '_t'] = b[1] / se; r[k + '_part_k'] = b[1] * v.sum() / 1e3
    rows.append(r)
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 40)
print(pd.DataFrame(rows).set_index('team').round(2).to_string())
