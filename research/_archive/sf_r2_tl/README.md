# sf_r2_tl: long-tilt candidates on baseline A+H13 and on the newest live data

Research only. Nothing was deployed and no orders were sent. Baseline = **H13 ladder** (live since 2026-01-26). Every Δ below is paired against the same ladder on unchanged Ŝ.

**Scripts** (`out/analyse.txt` holds every table):
- `bt_hist.py`: history engine. It uses the leaders60/re7 machinery: 550 d, 60 MW, re-clear on history curves plus self-impact with kr 0.0195.
  - Book A base = **7,889,550**, which reproduces 7.89M.
  - Book H13 base = 7,947,002.
- `live_reclear.py`: paired re-clear on the released live curves, using the re6 method.
  - Our logged orders are stripped from each curve.
  - d̂ is recovered from the logged ladder. The logged book matches A before 01-26 and H13 after.
  - The H13 ladder is rebuilt on Ŝ and on Ŝ′ and re-cleared on the base curve.
  - Validation: re-clearing the logged book reproduces logged PnL exactly (corr 1.0, 306,702 € = 306,702 €).
- `analyse.py`: paired statistics. It also runs re7's analytic proxy, which is the only option for the 20 MW phase.

**Data** (fetched read-only, cached in /tmp/tl, not committed):
- Market spreads: 2025-06-01..2026-01-27.
- Curves: up to 2026-01-30.
- Our logs: up to 2026-01-30.

**Live re-clear coverage:** 159 days from 07-31 to 01-30, 3173 h (about 20 h/day).
- Dropped hours: the 10 days 10-30..11-08 (no log), 15 days without Ŝ, and about 2.5 h/day where the traded Ŝ ≠ logged Ŝ (sign or ladder mismatch from an overlay).
- 20 MW phase (05-16..07-30): the logged books are 1 order × 20 MW from another ladder, so d̂ cannot be recovered. This phase uses the **proxy** only, on 06-01..07-30 (60 d).

## Variants (all gate-legal)
| name | definition |
|---|---|
| tilt3 / tilt1.5 / tilt6 | Ŝ + 3 / 1.5 / 6 in all hours (tilt6 = re3 cst6) |
| ev3 / ev1.5 | Ŝ + 3 / 1.5 in 17–23 UTC |
| c2e3 | Ŝ + 2 + 3·[17–23] |
| **rs3** (evening reshape) | +3 in 17–23, −3 in 10–16. 7 h each, so the net is 0 |
| rs3w | +3 in 17–23, −21/11 in 06–16. Net 0, wider midday |
| hb10_3 | re3: Ŝ + 3·HB_h·sign(EWMA hl 10 of daily (mean 06–16 − mean 20–23)), days ≤ D−2 |
| **gt3 / gev3** (gated) | tilt3 / ev3 only when the mean 17–23 spread of the last 20 full days ≤ D−2 is > 0. History gate-on share 36%. Live: off on 01-26..01-30 (trailing evening −8..−13) |

## History (550 d, 60 MW, book H13; book A in analyse.txt, same ranking, t lower by 0.2–0.35)
Short-market day = daily mean spread < 0 (262 of 550 days).
| variant | Δ (t) | ex-top-5 | H1 23-07..24-03 | H2 24-04..24-12 | short-mkt days | long-mkt days |
|---|---|---|---|---|---|---|
| **tilt3** | **+396k (2.21)** | +284k | +278k (2.16) | +118k (0.94) | −1019k | +1414k |
| **tilt1.5** | +204k (2.18) | +141k | +117k (1.72) | +88k (1.35) | −509k | +713k |
| tilt6 | +421k (1.25) | +210k | +450k | −30k | −2191k | +2612k |
| ev3 | +97k (1.19) | +35k | +62k | +35k | −354k | +451k |
| ev1.5 | +58k (1.39) | +19k | +25k | +33k | −166k | +223k |
| c2e3 | +291k (1.58) | +179k | +231k | +60k | −1083k | +1374k |
| rs3 | +66k (0.65) | −11k | +39k | +28k | **+83k (1.17)** | −17k |
| rs3w | −31k (−0.34) | −100k | −35k | +3k | +19k | −50k |
| hb10_3 | +296k (2.40) | +180k | +141k | +155k | −163k | +459k |
| gt3 | +38k (0.41) | −54k | +1k | +37k | −349k | +387k |
| gev3 | +16k (0.35) | −29k | −23k | +39k | −142k | +158k |

H13 lifts every tilt slightly relative to book A. tilt3 goes from t 1.87 to 2.21, because H13 trims the cost of the +20 aggressive half on the extra low-|Ŝ| hours that a tilt creates.

## Live 60 MW: paired re-clear on curves (07-31..01-30, 159 d, kr = 0; kr 0.0195 differs by ≤ 11k)
Short-market days: 66 of 155.
| variant | Δ (t) | ex-top-5 | Aug–Oct | Nov–Jan | short-mkt days | long-mkt days | 01-26..01-30 |
|---|---|---|---|---|---|---|---|
| **tilt3** | **+68k (1.53)** | **+17k** | +48k (1.95) | +20k (0.54) | −119k (−4.7) | +191k | −1k |
| tilt1.5 | +19k (0.85) | −8k | +8k | +11k | −59k | +78k | +3k |
| tilt6 | +149k (1.27) | +8k | +129k (1.74) | +20k (0.22) | −342k | +500k | −2k |
| ev3 | +16k (0.73) | −11k | +8k | +8k | −37k | +57k | −4k |
| ev1.5 | −1k (−0.06) | −14k | +1k | −2k | −19k | +19k | 0 |
| c2e3 | +25k (0.48) | −30k | +21k | +4k | −138k | +171k | −5k |
| rs3 | +19k (0.70) | −8k | +21k | −2k | **+29k (1.84)** | −6k | −4k |
| rs3w | +20k (0.75) | −8k | +5k | +14k | +21k (1.57) | +2k | −4k |
| hb10_3 | −12k (−0.34) | −51k | +8k | −20k | −20k | +8k | −2k |
| gt3 | +40k (1.18) | −4k | +33k (1.81) | +7k | −72k | +112k | 0 (gate off) |
| gev3 | +16k (0.83) | −11k | +6k | +9k | −26k | +42k | 0 (gate off) |

## Live proxy (re7 analytic, labelled PROXY): 20 MW vs 60 MW
| variant | 20 MW Jun–Jul (60 d) | 60 MW 07-31..01-26 | Aug–Oct | Nov–Jan | short-mkt days | ex-top-5 all |
|---|---|---|---|---|---|---|
| tilt3 | −16k (−0.60) | +93k (0.78) | +35k | +57k | −425k | −57k |
| tilt1.5 | −5k (−0.32) | +62k (1.03) | +24k | +38k | −199k | −14k |
| ev3 | +10k (0.84) | +90k (1.50) | +30k | +60k | −109k | +16k |
| ev1.5 | +5k (0.66) | +57k (1.79) | +18k | +38k | −48k | +18k |
| rs3 | +26k (1.72) | +21k (0.22) | −17k | +39k | +51k | −39k |
| rs3w | +33k (2.38) | +31k (0.40) | −24k | +55k | +45k | −11k |
| hb10_3 | +3k | −78k (−1.02) | −36k | −41k | −138k | −151k |
| gt3 | −4k | −28k (−0.29) | −26k | −3k | −305k | −129k |

The proxy assumes every order fills, so it overstates the evening tilts. Example: ev3 is +90k on the proxy and +16k on the re-clear. With a limit ladder at cap, a +3 tilt mostly moves limits by 3 € rather than adding MW. **The re-clear is the number to trust at 60 MW.**

## Short-market days (re1's concern)
Every net-long tilt pays on long days and loses on short days. The effect is strongly significant in both directions.
- tilt3, live: −119k on 66 short days, +191k on long days.
- tilt3, history: −1.02M on short days, +1.41M on long days.
- tilt3 raises our mean live net position from +8.7 to +12.2 MW (tilt1.5: +10.2, ev3: +9.9, rs3: +8.9).

So a tilt is a bet on the long-day share, not a skill gain. Only the net-zero reshape **rs3 gains on short days**: history +83k (t 1.17), live re-clear +29k (t 1.84), proxy +51k. It gives that back on long days, so its total stays small.

## Ranked candidates and tiers
| rank | variant | t hist (H13) | t live re-clear | z | hist ex-5 / live ex-5 | tier |
|---|---|---|---|---|---|---|
| 1 | **tilt3** | 2.21 | 1.53 | **2.64** | +284k / +17k | **Formally meets Tier B. It also meets the Tier A letter** (hist t ≥ 2, live not worse, ex-top-5 > 0 on both), but only by a margin. Caveats below |
| 2 | **tilt1.5** | 2.18 | 0.85 | **2.14** | +141k / −8k | **Tier B** (same sign, z ≥ 2; live ex-top-5 slightly negative, so not Tier A) |
| 3 | tilt6 | 1.25 | 1.27 | 1.78 | +210k / +8k | FAIL (z < 2; history H2 negative) |
| 4 | c2e3 | 1.58 | 0.48 | 1.45 | +179k / −30k | FAIL |
| 5 | ev3 | 1.19 | 0.73 | 1.35 | +35k / −11k | FAIL. Good on the proxy only (live-only, proxy-only evidence) |
| 6 | gt3 | 0.41 | 1.18 | 1.12 | −54k / −4k | FAIL |
| 7 | rs3 | 0.65 | 0.70 | 0.96 | −11k / −8k | FAIL. The only short-day hedge; monitor |
| — | hb10_3 | 2.40 | −0.34 | 1.45 | +180k / −51k | FAIL (live sign opposite, as in re3) |
| — | ev1.5, gev3, rs3w | ≤ 1.39 | ≤ 0.83 | ≤ 0.94 | | FAIL |

**Caveats on tilt3:**
- On book A, history t is 1.87. It clears 2 only on H13.
- History H2 has t 0.94. Live Nov–Jan has t 0.54, with no gain in the last 5 days.
- The 20 MW proxy is −16k.
- Live ex-top-5 is only +17k; it is −57k on the proxy.
- The gain is entirely a long-day-share bet. If the market turns short-dominant, it costs about 1.8k € per short day.

If the team wants one tilt, tilt1.5 is the lower-risk Tier B choice: half the short-day exposure, and t stays ≥ 2 on history. tilt3 has the larger expected value. In both cases this is a human regime call. Not deployed.

**The evening-reshape and gated ideas do not pass.** The trailing evening level was negative in late January: the 20-day 17–23 mean is −8..−13 on 01-26..01-30. So the Nov–Jan "long evening" regime that motivated ev3, rs3 and gev3 had already faded by the latest data.
