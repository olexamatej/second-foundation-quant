# sf_r3: does the v2r lag-1 overlay help or hurt? Paired same-day test (research only, nothing deployed)

**Verdict: keep lag1 ON. No arm passes Tier A or Tier B.** Turning the overlay OFF, or running it at half weight (γ×0.5), does not pass either tier.
- In history, OFF loses to ON: −476k over 550 days (t −1.80, ex-top-5 −690k). Weekends drive this (t −2.66).
- Live, OFF is +175k ahead (t 0.54), but the lead is noise. With the 5 best days removed it becomes −161k.
- The signs disagree, so z = (−1.80 + 0.54)/√2 = −0.89.
- The "crowded lag" story is not supported. The 10-09..10-27 loss was time, not lag1: on the same days, OFF is −30k vs ON (t −0.23).

## Question
The live book is `v2rs-kguard-nosolar-thermal-nuc-h13`, and its Ŝ_v2r includes `_v2r_core.overlay` = γ0 + γ1·mean spread of D−1 00–11 UTC. The live ON/OFF comparison was confounded by time: OFF ran 10-09..10-27 and ON ran on other days. So we scored the same days under each arm and took the paired daily difference.

## Arms (`arms.py`, `arch_rec.py`)
- **ON** = Ŝ_v2r, the live arm. The bot's own `strategy_v2r.predict` runs on the gate briefs rebuilt via the GET API, with the frozen model.
  - Against the VM log (/tmp/sfvm, 171 d) it matches exactly: corr 1.0000.
  - Against the local log (runs/live, 124 d up to 2026-02-07) it gives corr 0.9994.
- **OFF** = Ŝ_v2 (`p.s_v2`), which zeroes the overlay, γ0 included. This is the same thing the VM's `zero_overlay` did.
- **HALF** = Ŝ_v2 + 0.5·overlay.
- Each arm also gets the v2rb drift shift (K 0.5, hl 10, min 5, cap 15), computed on **its own** Ŝ history. For OFF this matches the VM's lag-free drift store.
- On live days, `thermal_merit.spread_adjustment` (the -thermal-nuc term) is added as well.

## Evaluation (`eval.py` → `out.txt`, `table.csv`)
- **Live proxy**: 403 complete days, 2025-01-01..2026-02-07. Sizing as in sf60_refit/vs_live.py: q = sgn·min(60, |Ŝ'|/0.039), pnl = q·spread − 0.02q².
  - The proxy ignores limit prices, so the v2rs split and H13 offsets do not affect it.
  - It was not scored against actual realised fills. Only one arm traded on any given day, so fills cannot give a paired comparison.
- **History**: 550 days, 2023-07..2024-12 (`arch_eval.py`). It uses the leaders60/crowd180 gate engine: DA-curve re-clear plus realised self-impact (k 0.0195), 60 MW, 10 orders, with the live ladder `strategy_v2rs.ladder` (v2rs + H13).
  - Reproduction check: the recorded v2rd Ŝ equals our ON (no drift) exactly, and the leaders60 base gives **7889.5k = 7.89M** ✓.
  - History has no thermal term.

Δ = arm − ON. Negative means switching away from lag1 loses money. ex5 = Δ with the 5 best Δ days removed. All values in k€ unless marked €/d.

### Live proxy (+drift +thermal), ON ≈ 7.25 k/d
| window | n | OFF Δ | OFF €/d | OFF t | OFF ex5 | HALF Δ | HALF t | HALF ex5 |
|---|---|---|---|---|---|---|---|---|
| all live | 403 | +175 | +434 | 0.54 | −161 | +152 | 0.88 | −56 |
| 25-01..03 | 90 | −198 | −2199 | −1.47 | −353 | −91 | −1.24 | −184 |
| 25-04..07-30 | 121 | +95 | +785 | 0.55 | −132 | +108 | 1.02 | −73 |
| 25-07-31..10-31 | 93 | +38 | +408 | 0.23 | −206 | +6 | 0.07 | −106 |
| 25-11-01..latest | 99 | +240 | +2422 | 1.43 | −26 | +130 | 1.55 | −2 |
| 10-09..10-27 (VM nolag1 period) | 19 | −30 | −1569 | −0.23 | −195 | −6 | −0.10 | −91 |

Weekday vs weekend, all live, Δ in €/d:
- OFF: weekday −125 (t −0.13), weekend +1832 (t 1.26).
- HALF: weekday +247 (t 0.47), weekend +705 (t 0.98).

Without drift the picture is the same: OFF +181k (t 0.57, ex5 −170k), HALF +46k (t 0.28).

### History, engine (+drift, v2rs+H13), ON ≈ 15.0 k/d
| window | n | OFF Δ | OFF t | OFF ex5 | HALF Δ | HALF t | HALF ex5 |
|---|---|---|---|---|---|---|---|
| 550 d | 550 | −476 | −1.80 | −690 | −143 | −1.05 | −257 |
| 2023H2 | 184 | −249 | −2.58 | −328 | −121 | −2.37 | −161 |
| 2024H1 | 182 | +11 | 0.06 | −192 | +31 | 0.33 | −71 |
| 2024H2 | 184 | −238 | −1.57 | −374 | −53 | −0.66 | −133 |

Weekday vs weekend, 550 d, Δ in €/d:
- OFF: weekday −140 (t −0.26), weekend −2664 (t −2.66).
- HALF: weekday +139, weekend −1249 (t −2.43).

Without drift: OFF −381k (t −1.37), HALF −153k (t −1.09).

### Tier verdict (arm vs current live ON)
| arm | t_hist | t_live | z | Tier A | Tier B | why |
|---|---|---|---|---|---|---|
| OFF | −1.80 | +0.54 | −0.89 | ✗ | ✗ | History says lag1 helps. Live is noise and ex5 < 0. Signs disagree. Worst live window −2.2k/d (Q1). |
| HALF | −1.05 | +0.88 | −0.12 | ✗ | ✗ | Same pattern, smaller. Live ex5 −56k. |
| keep ON (reverse view) | +1.80 | −0.54 | +0.89 | — | — | Best arm. History ex5 of ON−OFF is +136k, but it is not proven live (live ex5 of ON−OFF is −443k). |

## Reading
- Lag1 is a small term: overlay sd 5.9 €/MWh, mean ≈ 0.
- Live, it no longer predicts v2's residual: corr(overlay, spread − Ŝ_v2) = −0.005. In 2023–24 it earned about +0.9k/day, mostly on weekends.
- So the live evidence fits a decayed signal. Crowding is one possible cause. But the decay costs nothing measurable: live OFF−ON is +434 €/d at t 0.54, and its ex-top-5 is negative.
- The −7.4k/day seen during the 10-09..10-27 OFF period was a bad stretch for **both** arms (ON proxy −11.2k/d on the same days). Lag1 did not cause it.
- What would make OFF or HALF pass:
  - Tier B needs z ≥ 2 with the same sign on both sides. History would have to stop favouring ON, which the 550-day test contradicts.
  - Alternatively, live t ≈ +4.6 would be needed with history t −1.8, which is not a same-sign case anyway.
  - The only defensible rule change would be a weekday-only overlay, but no arm here supports it at t ≥ 2. Weekday OFF−ON is about 0 in both history and live.

## Files
- `fetch.py`: GET-only cache extension to 2026-02-08 (3 threads, 429 backoff).
- `arms.py`: live ON/OFF/thermal Ŝ.
- `arch_rec.py`: archive Ŝ split.
- `arch_eval.py`: archive engine re-clear.
- `eval.py`: tables and tiers.
- `walk.py`: a leftover walk-forward refit copy from the earlier agent. It is not used here.
- Rerun: `fetch.py 2026-02-08; arms.py 2025-01-01 2026-02-08; arch_rec.py 2023-05-02 2025-01-01 all; arch_eval.py; eval.py`. Caches are in /tmp/sfrefit, /tmp/sfrefit2.
