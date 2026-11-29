# s_wind_gate: midday (08–15) wind-surplus gate. Research only, nothing deployed. Verdict: KILL, all 4 variants.

Pre-registered in PREREG.md (V1 JCAP, V2 JLIN, V3 DCAP, V4 DLIN). `wg.py` runs the exact curve re-clear as a market-order increment over the logged live net, with self-check 0.998. `score.py` scores it, and `proxy28.py` runs the 2028 linear proxy plus diagnostics. Outputs are in out_*.txt.

| variant | S26 60 MW (k0.02) | S27 180 MW | z(S26,S27) | 2028 Jan–Mar proxy | 2028 Apr20–May28 (live net) | verdict |
|---|---|---|---|---|---|---|
| V1 z<−0.5 → midday q≤0 | −899 t−1.49 | −1,473 t−1.05 | −1.80 | 0 (never active) | +1,728 t1.06, ex5 −148 (5 days) | KILL |
| V2 +40·z midday | +410 t1.00, ex5 −150 | −161 t−0.14 | +0.61 | −433 t−1.54 | +374 t0.21 | KILL |
| V3 dv>0.5 → midday q≤0 | −119 t−1.06 | −1,473 t−1.49 | −1.80 | 0 (never active) | −3,111 t−0.94 | KILL |
| V4 −30·dv midday | −76 t−0.64 | −915 t−1.51 | −1.52 | −2 t−1.90 | −730 t−0.59 | KILL |
k 0.028 gives the same results within ±4 %. Placebo was not run, because no variant passes the first gate (both summers > 0).

## Why it fails
- On the example day 2028-04-28 the gate-known signals pointed the wrong way: jump z = +2.14 (wind expected below the DA view, so buy) and dv = −0.05. The +5.1 GW wind surplus could not be seen at the gate. No rule built on these features would have cut that long.
- The signals do carry information. On days with z < −0.5, the midday spread averages −3.8 EUR (n 296), against +2.4 on all days; corr(z, midday spread) is +0.14. The live jump leg (80/40 MW/z, w 0.5 for 12–17) already uses this. The midday long that remains on those days earns money, so cutting it (V1, V3) loses, with tail days down to −162k (2027-08-28).
- V2 adds more midday jump weight. It is positive in S26 but ≈0 or negative in S27 and the newest 60 days (t −2.0). The jump weight at midday is already about right.

## Recommendation
- Make no change. The losses on wind-surplus days are forecast misses that the gate cannot see. They are not a gate-legal pattern.
- What still varies on such days is size, not direction. The post-loss size guard (x0.75), already live, is the existing tool for that.
