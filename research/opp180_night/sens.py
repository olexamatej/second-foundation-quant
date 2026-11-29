"""POST-HOC checks (not part of the pre-registered grid): neighbours of the residual-shape tilts, the true out-of-sample
window of mid180_persist E1 (its data ended 2027-04-17), and the night leg's share. Output: out_sens.txt."""
import numpy as np, pandas as pd
import cand as C

rows = {
    'D_res14x2 (=E1)': C.GRID['D_res14x2'][0],
    'A_res14x2_gate': C.GRID['A_res14x2_gate'][0],
    'A_res14x1_gate': C.gated(C.mask(1 * C.trail(C.RES, 14), C.ALL)),
    'A_res28x2_gate': C.gated(C.mask(2 * C.trail(C.RES, 28), C.ALL)),
    'A_res7x2_gate': C.gated(C.mask(2 * C.trail(C.RES, 7), C.ALL)),
    'D_res28x2': C.mask(2 * C.trail(C.RES, 28), C.DAYH),
    'night leg of A_res14x2_gate': C.mask(C.GRID['A_res14x2_gate'][0], C.NIGHT),
}
print('\n\n=== post-hoc sensitivity (K 0.0195 | K 0.03)')
for name, dq in rows.items():
    out = []
    for K in (0.0195, 0.03):
        x = C.pnl(dq, K)
        r3 = x[C.PER == 'r3'].dropna(); hist = x[C.PER == 'hist'].dropna()
        oos = r3[r3.index >= '2027-04-18']
        ex5 = r3.sort_values().iloc[:-5].mean()
        z = (C.t(hist) + C.t(r3)) / np.sqrt(2)
        out.append(f'hist {C.f(hist)} r3 {C.f(r3)} after-04-17 {C.f(oos)} ex5 {ex5:+.0f} z {z:+.2f}')
    print(f'{name:28s} ' + ' | '.join(out))
gate = C.pnl(C.GRID['A_res14x2'][0], 0.0195).fillna(0).shift(2).rolling(28, min_periods=10).sum() > 0
print('\ngate ON share by period:', {p: round(float(gate[C.PER == p].mean()), 2) for p in ('hist', 'r1', 'r2', 'r3')})
