# sf_re_re2 — market regime map, persistence and gate-legal detectors

Scripts: `regimes.py` (writes `data/regimes/regimes.parquet`, not committed), `analyze.py`, `detect.py` (→ `detectors.csv`), `vs_book.py`, `lag.py`. The `*_out.txt` files hold the raw outputs.
Data: history gate frame 2023-01..2024-12 (731 d). Live 2025-01-01..12-28 (352 d, 337 with all 24 h) comes from `/tmp/sfm/r_*.json` (to 10-15), plus `/tmp/sfm/pnl.jsonl` and `runs/live/pnl.jsonl` realised−DA for the hours we traded.

## Regime definitions (one row per day in regimes.parquet)
- `mean, night(00-05), morning(06-10), midday(11-16), evening(17-23)`: block mean spread. `wk_*` and `mo_*` are the ex-post weekly and monthly means.
- `day_type`: `trend` when ≥75 % of hours share the day-mean sign, otherwise `mixed`. `trend_dir` is long, short or none.
- `level`: weekly mean > +5 long, < −5 short, otherwise flat. `vol`: tercile of the intraday sd. `midday_sign`, `weekend`, `season`.
- `driver`: history uses the largest mean |actual−DA forecast| MW among wind, solar and load. Live uses the largest oracle component €. The two are not comparable.
- Gate-legal features: `m_gate` = mean of D−1 00..10. `x_gate` = 24 h mean ending D−1 10:00. `detect.feats` adds EWMAs of D−2 daily means (hl 1–30), the `+m` blend (EWMA + 0.5·m_gate)/1.5, the sign streak and CUSUM(k=5,10).

## Findings
| | hist | live |
|---|---|---|
| trend days (share) | 53 % (long 191 / short 196) | 56 % (91 / 107) |
| daily-mean autocorr lag1 / lag2 / lag7 | 0.32 / 0.13 / 0.04 | 0.18 / 0.07 / 0.07 |
| midday autocorr lag1 | 0.19 | 0.14 |
| trend_dir run length (mean, max) | long 1.6 (6), short 1.7 (7) | 1.6 (7), 1.6 (5) |
| P(long→long), P(short→short) | 0.38, 0.42 | 0.38, 0.37 |
| weekly-level run (mean wks of 7 d) | ~11 d, max 35 | ~10 d, max 35 |
| sign(m_gate) hits day sign / midday sign | 57 % / 55 % | 58 % / 54 % |

- **Regimes are short.** Day-level direction persists about 1.6 days. Weekly level regimes last about 10 days. Every detector has the wrong sign versus the ex-post weekly regime on 26–35 % of days (`lag.py`). Median detection lag looks like 0–2 d, but that is only because the fast signals flicker. No detector holds a regime stably.
- **Monthly midday level is not seasonal:** Aug 2023 +6.0, Aug 2024 −20.4, Aug 2025 +23.1. Live 2025 months: Mar–Jun −9..−14 (short), Aug +10.5 (midday +23), Nov–Dec +6..+10.
- **August 2025 was not a trend.** Day means swung between −72 and +91, and there were only a few more long trend days than usual. The month was long because a few huge midday days (08-05 +126, 08-11 +195, 08-15 +145, 08-24 +154 midday) outweighed the others.

### Overlay test: standalone ±60 MW on all 24 h by detector sign, frictionless, no impact
| signal | thr | hist €/d | hist t | hist ex-top5 | live €/d | live t | Aug 07-31..08-28 k€/d |
|---|---|---|---|---|---|---|---|
| m_gate (D−1 00-10 sign) | 0 | 8911 | 4.86 | 7837 | 5310 | 1.88 | +8.0 |
| ewm20+m | 0 | 9895 | 5.42 | 8828 | 6247 | 2.22 | **+14.8** |
| ewm14+m | 0 | 10020 | 5.49 | 8954 | 5296 | 1.88 | +9.1 |
| ewm5+m | 1 sd | 6529 | 6.21 | 5597 | 5650 | 3.45 | −0.7 |
| ewm20 (pure slow, no m) | 0 | 3422 | 1.84 | 2348 | 7024 | 2.50 | −3.8 |
| ewmMid14 (midday-only level) | 0 | 3484 | 1.88 | 2411 | 5318 | 1.89 | **+18.1** |
| CUSUM k=5 | 0 | 3100 | 1.67 | 2006 | 4262 | 1.51 | −18.1 |
| streak ≥1 | 1 | 4566 | 4.89 | 3591 | 2456 | 2.20 | +0.2 |
For reference, full_buy averaged +18.1 k€/d in August and the leaders made 13.5 k€/d.

**How much of this our book already carries (`vs_book.py`):** our history backtest (sf60_a5 OWN, 550 d) averages 14.4 k€/d and correlates 0.36–0.47 with these overlays (beta 0.26–0.51). On live at 60 MW (91 d) our book averages −0.4 k€/d, with corr 0.17 to m_gate and beta 0.11. **On live we carry almost none of the m_gate signal, while on history our model largely already has it.** That fits the brief: the leaders' direction matches sign(D−1 00–10) 66–76 % of the time, and m_gate standalone made +5.3 k€/d at 60 MW live versus our −0.4 k€/d.

### Answer to the key question
**No pure slow detector (EWMA hl ≥ 7 d, CUSUM, streak) catches August 2025 early and also passes history.** The slow EWMAs and the midday-level EWMA catch August (+9..+18 k€/d) but have history t < 2. CUSUM is badly wrong: it stayed short all through August. The signals that both catch August and score history t > 5 all lean on **m_gate**, the D−1 morning lag-1 signal. That signal already failed as a *replacement* (lag1 copy, −1.8M hist), because our history book already contains it. So the August edge is not a "regime detector" edge. **It is the lag-1 level signal, which our live book is not expressing** (live beta ≈ 0.1 versus about 0.3–0.5 in the backtest).

## Ranked fix candidates (none PASS yet: increment vs book not backtested)
1. **Live-vs-backtest exposure audit to m_gate (highest value, cheap).** Compare live daily beta to the m_gate overlay (0.11) with the backtest beta on the same days, by running bt.py on the live 2025 days. If the live book under-expresses the signal (lag1 disabled 10-09..10-29 is part of it), fix the cause rather than adding a lean. Evidence: corr live 0.17 vs hist 0.36, and m_gate standalone live +5.3 k€/d vs our −0.4 k€/d.
2. **Additive m_gate-sign lean of k MW (10–20 MW) on top of the book, with net clipped to ±60.** Standalone overlay: hist t 4.9, live t 1.9, ex-top5 positive on both. It must be re-scored inside bt.py because cap clipping and the existing lag-1 content will shrink it. PASS is unknown.
3. **ewm20+m sign lean.** Best August catcher among signals with hist t > 5 (+14.8 k€/d standalone in August, hist t 5.4, live t 2.2). It is the same m_gate content plus a slow tilt, so test it as a variant of candidate 2.
4. **Midday-only slow level (ewmMid14) — live-only, do not deploy.** Hist t 0.9–1.9 fails; it is August-specific.
Rejected: CUSUM (fails August and history), pure slow EWMA (hist t < 2), streak (live t 0.4 at thr 0).
Caveats: frictionless, no impact tax (60 MW full positions pay a few % of the spread). Live `driver` labels differ from history. Live days after 10-15 contain only hours we traded.
