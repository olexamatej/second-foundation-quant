"""Reconstruct the live unified-MM centre per hour (2027-09-11.. config constant) from runs/live logs and split it into legs.
R_adj = r_hat(bld, ew5 bias) + 0.6*q_target + LOAD_F2(-6*jlz*w); q_target = 0.641*s_pre + 2*shape14 + 80*z*w + rest.
net = convex MM ladder evaluated at cleared DA (8..44 EUR, POWER 1.5, 10 tranches, cap 180)."""
import json, re
import numpy as np, pandas as pd
R = '/home/dev/projects/personal/second-foundation-quant'
h = pd.read_csv('/tmp/sfk/cmp/r3new.csv'); h['t'] = pd.to_datetime(h.delivery_utc, utc=True)
h = h.rename(columns={'market.spread_eur_mwh': 'y', 'market.day_ahead_price_eur_mwh': 'da', 'team.pnl_eur': 'pnl', 'team.net_energy_mwh': 'q'})
h['se'] = (h['forecasts.solar.realised_mw'] - h['forecasts.solar.da_view_mw']) / 1e3
h['day'] = h.t.dt.strftime('%Y-%m-%d'); h['h'] = h.t.dt.hour; h['rt'] = h.da + h.y
h = h[h.y.notna()].set_index('t').sort_index()
k = lambda t: pd.Timestamp(t).tz_convert('UTC')
raw = {}
for l in open(f'{R}/runs/live/rhat_mm_raw.jsonl'):
    r = json.loads(l); raw[k(r['delivery_utc'])] = (r['v2_raw'], r['arch_raw'])
pre = {k(json.loads(l)['delivery_utc']): json.loads(l)['s_hat'] for l in open(f'{R}/runs/live/v2rb_shat.jsonl')}
post = {}
for l in open(f'{R}/runs/live/shat_final.jsonl'):
    r = json.loads(l)
    for p, s in zip(r['products'], r['s_hat']): post[k(p)] = s
h['v2'] = [raw.get(t, (np.nan, np.nan))[0] for t in h.index]; h['ar'] = [raw.get(t, (np.nan, np.nan))[1] for t in h.index]
h['spre'] = [pre.get(t, np.nan) for t in h.index]; h['spost'] = [post.get(t, np.nan) for t in h.index]
# bot.out per-day: shape, jz, jlz, b_v2, b_arch
B = {}; cur = {}
for line in open(f'{R}/runs/live/bot.out'):
    if line.startswith('hour shape:'):
        cur = {'shape': {int(a): float(b) for a, b in re.findall(r'(\d+):([+-][\d.]+)', line[11:])}}
    m = re.search(r'rhat-unified.*jz=([+-][\d.]+) jlz=([+-][\d.]+).*b_v2=([+-][\d.]+|nan) b_arch=([+-][\d.]+|nan)', line)
    if m: cur.update(jz=float(m[1]), jlz=float(m[2]), bv2=float(m[3]), bar=float(m[4]))
    m = re.search(r' day=(\d{4}-\d\d-\d\d) orders', line)
    if m and cur: B[m[1]] = cur; cur = {}
print('bot.out days', len(B), min(B), max(B))
# own shape14 (lag-2) as in hour_shape
P = h.pivot_table(index='day', columns='h', values='y'); P = P.sub(P.mean(1), axis=0)
P.index = pd.to_datetime(P.index); P = P.asfreq('D')
SH = {N: P.shift(2).rolling(N, min_periods=max(5, N // 2)).mean() for N in (14, 28)}
dd = pd.to_datetime(h.day)
for N, M in SH.items(): h[f'sh{N}'] = [M.at[d, hh] if d in M.index else np.nan for d, hh in zip(dd, h.h)]
h['sh_log'] = [B.get(d, {}).get('shape', {}).get(hh, np.nan) for d, hh in zip(h.day, h.h)]
for c in ('jz', 'jlz', 'bv2', 'bar'): h[c] = h.day.map(lambda d: B.get(d, {}).get(c, np.nan))
# causal per-hour EWMA bias (hl 5 d, 21 d, days <= D-2)
for c, b in (('v2', 'b2'), ('ar', 'ba')):
    E = (h.rt - h[c]).to_frame('e').assign(day=pd.to_datetime(h.day), hh=h.h).pivot_table(index='day', columns='hh', values='e').asfreq('D')
    w = 0.5 ** (np.arange(21)[::-1] / 5.0)
    M = E.shift(2).rolling(21, min_periods=3).apply(lambda v: np.nansum(v * w[-len(v):]) / np.sum(w[-len(v):][~np.isnan(v)]) if (~np.isnan(v)).any() else np.nan, raw=True)
    h[b] = [M.at[d, hh] if d in M.index else np.nan for d, hh in zip(dd, h.h)]
wh = np.where(h.h < 12, 1.0, np.where(h.h < 18, 0.5, 0.0))
h['w'] = wh
h['rhat'] = 0.5 * (h.v2 + h.b2) + 0.5 * (h.ar + h.ba)
qcap = lambda s: np.sign(s) * np.minimum(180, 0.025 * np.abs(s) / 0.039)
h['qt'] = np.where(h.h < 6, 40 * h.jz, qcap(h.spost))
h['q_shat'] = np.where(h.h < 6, 0, 0.025 * h.spre / 0.039)
h['q_shape'] = np.where(h.h < 6, 0, 2 * h.sh_log.fillna(h.sh14))
h['q_jump'] = np.where(h.h < 6, 40 * h.jz, 80 * h.jz * wh)
h['q_rest'] = h.qt - h.q_shat - h.q_shape - h.q_jump
h['extra'] = np.where(h.h < 6, 25 * h.jz, np.where(h.h >= 18, 12 * h.jz, 0)) - 6 * h.jlz * np.where(h.h < 12, 1, .5)
h['radj'] = h.rhat + 0.6 * h.qt + h.extra
u = np.linspace(0, 1, 10); OFF = 8 + 36 * u; WT = (0.2 + u) ** 1.5; WT /= WT.sum(); QT = np.floor(180 * WT * 1000) / 1000
def ladder(x):  # x = centre - DA ; buys fill if DA <= centre-off
    x = np.asarray(x, float); return np.where(np.isnan(x), np.nan, (QT[None] * (x[:, None] >= OFF[None])).sum(1) - (QT[None] * (-x[:, None] >= OFF[None])).sum(1))
h['qhat'] = ladder(h.radj - h.da)
h.to_parquet(R + '/research/s_apr_midday/recon.parquet')
