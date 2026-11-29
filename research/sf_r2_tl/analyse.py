"""Paired stats: history (out/hist_<book>_<v>.csv) and live re-clear (out/live_hourly.csv) plus the re7 analytic proxy
for the 20 MW phase (no matching curves/ladder there). Writes out/analyse.txt."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; OUT = Path(__file__).resolve().parent / 'out'
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from bt_hist import VARIANTS, adjust
from bot import backtest as bk
V = [v for v in VARIANTS if v != 'base']

def t(x): x = np.asarray(x, float); return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
def ex5(x): return x.sort_values().iloc[:-5].sum()
def st(x): return f"{x.sum()/1e3:+.0f}k ({t(x):+.2f})" if len(x) else 'n/a'

lines = []
def P(*a): lines.append(' '.join(str(x) for x in a)); print(*a)

# ---------- history
arch = bk.newest_archive(bk.DEFAULT_HISTORY); pr = bk.load_prices(arch)
pr['day'] = pr.delivery_utc.dt.floor('D').dt.strftime('%Y-%m-%d')
dmean = pr.groupby('day').spread.mean()
for b in ('A', 'H13'):
    base = pd.read_csv(OUT / f'hist_{b}_base.csv').set_index('day').pnl; base.index = base.index.astype(str).str[:10]
    P(f'\n## History 550 d, book {b}: base {base.sum()/1e6:.3f}M')
    mid = base.index[len(base) // 2]
    sm = dmean.reindex(base.index)
    P(f'halves split at {mid}; short-market days (daily mean spread<0): n={int((sm<0).sum())}')
    P('| variant | Δ all (t) | ex-top-5 | H1 | H2 | short-mkt days (n) | long-mkt days |')
    P('|---|---|---|---|---|---|---|')
    for v in V:
        x = pd.read_csv(OUT / f'hist_{b}_{v}.csv').set_index('day').pnl; x.index = x.index.astype(str).str[:10]
        d = (x - base).dropna()
        P(f"| {v} | {st(d)} | {ex5(d)/1e3:+.0f}k | {st(d[d.index<mid])} | {st(d[d.index>=mid])} | {st(d[sm.reindex(d.index)<0])} | {st(d[sm.reindex(d.index)>=0])} |")
        if b == 'H13': json.dump({'t': t(d)}, open(OUT / f'th_{v}.json', 'w'))

# ---------- live re-clear (60 MW phase, H13 ladder on both sides)
R = pd.read_csv(OUT / 'live_hourly.csv')
m = pd.read_json('/tmp/tl/mkt.jsonl', lines=True); m['t'] = pd.to_datetime(m.delivery_start, utc=True); m = m.drop_duplicates('t')
m['day'] = m.t.dt.strftime('%Y-%m-%d'); m['h'] = m.t.dt.hour
mday = m.groupby('day').spread_eur_mwh.mean()[m.groupby('day').size() == 24]
for kr in ('0.0', '0.0195'):
    D = R.groupby('day')[[f'{v}|{kr}' for v in VARIANTS]].sum()
    base = D[f'base|{kr}']
    sm = mday.reindex(D.index)
    P(f'\n## Live re-clear 07-31..{D.index.max()} ({len(D)} d, {len(R)} h), book H13, kr={kr}. base {base.sum()/1e3:.0f}k; short-mkt days n={int((sm<0).sum())} (of {int(sm.notna().sum())} with full market)')
    P('| variant | Δ all (t) | ex-top-5 | Aug–Oct (07-31..10-29) | Nov–Jan (10-30..) | short-mkt days | long-mkt days | since H13 live (01-26..) |')
    P('|---|---|---|---|---|---|---|---|')
    for v in V:
        d = D[f'{v}|{kr}'] - base
        P(f"| {v} | {st(d)} | {ex5(d)/1e3:+.0f}k | {st(d[d.index<='2025-10-29'])} | {st(d[d.index>='2025-10-30'])} | {st(d[sm<0])} | {st(d[sm>=0])} | {st(d[d.index>='2026-01-26'])} |")
        if kr == '0.0':
            json.dump({'t': t(d), 'ex5': ex5(d)}, open(OUT / f'tl_{v}.json', 'w'))

# ---------- re7 analytic proxy, all live hours with logged Ŝ (20 MW cap ≤07-30, 60 MW after)
SH = {}
for f in ['/tmp/sfm/v2rb_shat.jsonl', str(ROOT / 'runs/live/v2rb_shat.jsonl')]:
    for l in open(f): r = json.loads(l); SH[pd.Timestamp(r['delivery_utc'])] = r['s_hat']
m['shat'] = m.t.map(SH); q = m[m.shat.notna()].copy(); q = q[q.groupby('day').h.transform('size') == 24]
q['cap'] = np.where(q.day <= '2025-07-30', 20.0, 60.0)
days = pd.to_datetime(sorted(q.day.unique()), utc=True)
ev = m[m.h >= 17].groupby('day').spread_eur_mwh.mean().reindex(mday.index)
blk = (m[m.h.between(6, 16)].groupby('day').spread_eur_mwh.mean() - m[m.h >= 20].groupby('day').spread_eur_mwh.mean()).reindex(mday.index)
evi = pd.Series(ev.values, index=pd.to_datetime(ev.index, utc=True)); bli = pd.Series(blk.values, index=pd.to_datetime(blk.index, utc=True))
F = {}
for d in days:
    e = evi[evi.index <= d - pd.Timedelta(days=2)].iloc[-20:]; b = bli[bli.index <= d - pd.Timedelta(days=2)].iloc[-240:]
    hb = np.nan
    if len(b) >= 10:
        w = 0.5 ** (((d - b.index) / pd.Timedelta(days=1)).to_numpy(float) / 10); hb = float(np.sum(w * b.to_numpy()) / w.sum())
    F[d.strftime('%Y-%m-%d')] = (float(e.mean()) if len(e) >= 10 else np.nan, hb)
fd = {'ev20': q.day.map(lambda x: F[x][0]).to_numpy(), 'hb10': q.day.map(lambda x: F[x][1]).to_numpy()}
def ppnl(s):
    pos = np.sign(s) * np.minimum(q.cap.to_numpy(), np.abs(s) / (2 * 0.0195))
    return pd.Series(pos * (q.spread_eur_mwh.to_numpy() - 0.0195 * pos), index=q.index).groupby(q.day).sum()
pb = ppnl(adjust(q.shat.to_numpy(), q.h.to_numpy(), fd, 'base'))
sm = mday.reindex(pb.index)
P(f'\n## Live analytic proxy (re7: pos = sgn·min(cap,|Ŝ\'|/2K), K 0.0195), {q.day.min()}..{q.day.max()}, {len(pb)} d. 20 MW = ≤07-30 (n={int((pb.index<="2025-07-30").sum())})')
P('| variant | 20 MW Jun–Jul | 60 MW all | Aug–Oct | Nov–Jan | short-mkt days | ex-top-5 all |')
P('|---|---|---|---|---|---|---|')
for v in V:
    d = ppnl(adjust(q.shat.to_numpy(), q.h.to_numpy(), fd, v)) - pb
    P(f"| {v} | {st(d[d.index<='2025-07-30'])} | {st(d[d.index>='2025-07-31'])} | {st(d[(d.index>='2025-07-31')&(d.index<='2025-10-29')])} | {st(d[d.index>='2025-10-30'])} | {st(d[sm<0])} | {ex5(d)/1e3:+.0f}k |")
    json.dump({'t20': t(d[d.index <= '2025-07-30'])}, open(OUT / f'tp_{v}.json', 'w'))

# ---------- tier summary (history H13 t, live re-clear t)
P('\n## Combined z = (t_hist_H13 + t_live_reclear)/√2')
P('| variant | t hist | t live | z | live ex-top-5 | t live 20 MW proxy |')
P('|---|---|---|---|---|---|')
for v in V:
    a = json.load(open(OUT / f'th_{v}.json'))['t']; b = json.load(open(OUT / f'tl_{v}.json')); c = json.load(open(OUT / f'tp_{v}.json'))['t20']
    P(f"| {v} | {a:+.2f} | {b['t']:+.2f} | {(a+b['t'])/np.sqrt(2):+.2f} | {b['ex5']/1e3:+.0f}k | {c:+.2f} |")
(OUT / 'analyse.txt').write_text('\n'.join(lines) + '\n')
