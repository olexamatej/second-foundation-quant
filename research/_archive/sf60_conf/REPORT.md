# sf60_conf: confidence-scaled sizing of v2rs @60 MW: FAIL, no change

Pre-registered in `PREREG.md` before any run. Code `conf.py`, outputs `out_hist.txt`, `out_live.txt`, `out/*.csv`.
History = 550 d gate engine (leaders60/bt.py settle, clear_book + self-impact). Base 7 889 550 matches parity.
Live = 2025-01..09 replay (235 d, analytic proxy as sf60_level, K 0.02, base 2 503k).
PASS = hist t ≥ 2, live Δ ≥ 0, and hist ex-top-5 > 0.

| variant | hist Δ k€ (t) | hist ex-top5 | live Δ k€ (t) | live ex-top5 | live 07-31+ | verdict |
|---|---|---|---|---|---|---|
| (a) confd: m = ref σ̂/σ̂_D, all hours | +2.4 (0.46) | −3.2 | +6.5 (1.36) | −1.3 | +3.4 | FAIL |
| (a) confh: σ̂ per hour | −4.4 (−0.56) | −10.6 | −1.2 (−0.18) | −9.0 | +2.1 | FAIL |
| (b) coh0.3 | −21.4 (−1.29) | −37.7 | −13.7 (−0.73) | −30.3 | −10.8 | FAIL |
| (b) coh0.5 | −0.0 (0.00) | −23.9 | −16.2 (−0.68) | −41.8 | −3.9 | FAIL |
| (b) cohlin | −3.5 (−0.23) | −16.8 | −19.5 (−1.15) | −34.5 | −7.1 | FAIL |
| (c) asym0.5: sells × 0.5 when 10-d mean spread > 0 | +44.1 (1.69) | +18.5 | −14.2 (−0.69) | −39.9 | +3.5 | FAIL |
| (c) asym0.75 | +11.2 (1.21) | +1.4 | −9.7 (−1.21) | −17.7 | +1.9 | FAIL |

Reading: at 60 MW the 60 MW cap binds on most hours, so a confidence multiplier above 1 does nothing.
Every variant ends up as "smaller in some hours", and the effects are ±0.5 % of base. asym0.5 is the
only one close to the bar on history (t 1.69, ex-top-5 positive), but it loses on the 2025 live replay
and is +3.5k on the Aug window. Seven variants were tested, so t 1.7 is noise-level.
This does not touch the 177k same-side gap: that gap is Ŝ quality per hour, not size.
Deployable diff: none.
