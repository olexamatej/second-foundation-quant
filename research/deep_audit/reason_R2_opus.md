# Deep audit: reasoner R2_opus. Lens: evaluation methodology and the 180 MW cap decision

Data cut: dashboard per-team daily PnL `data/krejzac/days/*.json` (542 days, to sim 2026-06-26) and the C7 pickles in `/tmp/audit_c7/`.
Scripts are in `/tmp/R2_opus/`, run with `.venv/bin/python` from the repo root:
- `panel.py`: team × day panel
- `qmax_sim.py`: rank Monte Carlo (output in `qmax_sim.out`)
- `weights.py`: prior-weighted summary
- `crowd_ramp.py`: field size around the 20→60 switch
- `paired_monitor.py`: monitoring power
- `conviction_blocks.py`: |Ŝ| split by quarter

Everything is read-only. Nothing in `bot/` was touched.

---

## TL;DR

1. **Cap decision.** Do not pre-commit to Qmax 60 for the whole phase. Under every world in which our 60 MW book still has a non-negative edge, the rank objective favours more size. Weighted over my priors:

   | cap | P(top-5) | P(top-3) | E[final PnL] |
   |---|---|---|---|
   | Qmax 60 | 5.3% | 1.5% | 2.68M |
   | Qmax 120 | 8.7% | 2.5% | 2.68M |
   | Qmax 180 | 15.3% | 7.0% | 2.38M |

   The only world where Qmax 60 clearly wins is the "crowd ×1.68" world (W4). In that world **Qmax 60 still loses money** (−1.8k/day) and we finish about 16th whatever cap we choose. So Qmax 60 is a poor hedge: it gives up the upside in the good worlds and does not save us in the bad one.

   **My position:** go to **180 on high-conviction hours (|Ŝ| ≥ 15)** and **≤ 60 on low-conviction hours**. If only a single knob can be changed, use **Qmax 120 for the first ~20 settled 180 MW rounds**, then switch by a *crowd-volume* trigger, not a PnL trigger (detail in §5a).

2. **Root cause of the 20→60 collapse.**
   - Mostly a **shared-signal pool that did not grow with the cap**. Across all 21 teams, tripling the cap left mean PnL ×0.96 while std went ×2.74. The field's oracle capture fell from 9.2% to 2.4%.
   - Plus **binary full-cap sizing on a signal whose day-direction skill fell to a coin flip** (62% → 51%).
   - Overlays and churn are second-order.

3. **Evaluation.** The current tiers cannot answer the questions that matter now (size, crowd, regime), and they are both too loose and too strict:
   - Too loose: Tier B z ≥ 2 against an expected max-of-110-nulls z of about 3.07.
   - Too strict: history vetoes live-only effects.

   **PnL-based switching inside the 180 MW phase is statistically impossible.** Detecting a 5k/day change takes about 760 paired days even after subtracting the field median. Triggers must therefore be mechanism-based.

---

## 1. State: where we are and why

**Verified standing** (dashboard to sim 06-26, `panel.py`):

| | total |
|---|---|
| us | 1,549k, rank 8 |
| #5 2Good2BeTrue | 1,864k (+315k) |
| #1 Els | 2,671k (+1.12M) |

C7's leaderboard snapshot at as_of 06-25 gives 264.5k to #5 and 1.153M to #1. Both views agree to within a few days of PnL.

60 MW phase, our numbers:

| | value |
|---|---|
| mean/day | 2,217 (330 days, dashboard) |
| std/day | 33.9k |
| per-day t | ≈ 1.0–1.2 |
| (us − field median) | −935/day |
| quarters where (us − field median) > 0 | 1 of 4 (2026Q1 +2.2k; others −1.5k to −3.2k; `paired_monitor.out`) |

**Root causes, ranked:**

1. **Shared-signal pool, crowding (strongest evidence). I disagree with the "K contradictory" framing.**
   - The clean test needs no collinear regression. Across the 21 teams, the 20→60 step changed **mean ×0.96 and std ×2.74** (median team, `panel.py`).
   - The field's aggregate PnL per unit of oracle fell from 9.2% (Jun–Jul 2025, 20 MW) to 7.4% (Aug), 6.2% (Sep–Dec) and 2.4% (H1 2026) (`crowd_ramp.out`).
   - Whatever the micro-mechanism (impact K, crowd taking the same side, or both), *the extractable pool did not scale with the cap*. It shrank over time as teams learned.
   - We were the most "fundamental-Ŝ" team, which is the most crowded position: the crowd corr with Ŝ is 0.69–0.81 and its size grew ×3.36 (C5/C2).
   - The field ramped fast. Its summed |implied MW| went 121 → 148 in the first 60 MW week → 270 in the rest of August, so it adapted within ~10–30 rounds.

2. **Signal skill fell to a coin flip on day direction.**
   - Day-direction hit 62% → 51%. Lag-1 market autocorrelation 0.21 → 0.09 (C10).
   - The 20 MW lead was partly a persistence-friendly regime, and lag-1 and drift-shift are persistence bets.
   - This is not separable from (1). A crowd that trades the lag-1 signal kills its persistence.

3. **Sizing is binary.** q = cap whenever |Ŝ| ≥ 2.3 EUR (C7 §5). At 60 MW:
   - hours with |ŝ| < 15 earned **38 EUR/day (t 0.04, n 225)**;
   - hours with |ŝ| ≥ 15 earned **3.1k/day (t 1.74)**, positive in all 3 quarters (`conviction_blocks.out`).

   We triple variance on hours with zero edge. That is why our std went ×2.7 while the mean halved.

4. **Overlay churn and process (weak).** The strategy-label segments are not paired, and none shows a significant effect (C7 §1). It cost credibility and a few rounds; it is not the 1.1M gap.

5. **Leaders' "secret".** The leaders carry the *same* per-day risk as we do (std 36–46k) but capture 7.9% of the oracle against our 3.6%. The gap is concentrated in wind/trend days (C10: −799k of −867k). Their PnL correlates with ours at 0.5–0.68, so they trade a similar signal with better day-direction calls. There is no evidence they are smaller or hedged.

## 2. Local optimum?

Yes. Of about 110 verdicts, all ~11 passes are tiny tweaks of the v2 Ŝ pipeline, and every overlay family has produced history-vs-live sign flips. The programme is searching inside one signal family whose live day-direction skill is about 0.

Fundamentally different options, ranked by what is *doable before 07:00*:

1. **Conviction-shaped size (doable; see §5).** Size where |Ŝ| is large and go flat or small elsewhere.
   - The old "conf" KILL (history t −2.43) came from a crowd-free history. That is exactly where it should fail, because in history small-|Ŝ| hours still have edge.
   - Live, they have none.
2. **Crowd-aware book (not doable safely now).** The released `day-ahead-curves` contain everyone's orders. A crowd-net-by-hour feature to *avoid or fade* hours where the crowd is heavy on our side is the one genuinely new information source. Ŝ_eff was killed, but on a proxy with collinear crowd/Ŝ.
3. **Day-level direction model.** Trend days carry the gap. It was never tested as a replacement, only as an overlay (C3/C4).
4. **Two-sided band orders** (C8): an unused lever. They are mechanically safe because a buy below a sell cannot both fill. Edge is unknown.

## 3. Blind spots

- **The score objective is rank, not EV.** Nobody has written down which ranks matter (top-1, top-3, top-5?). The 60-vs-180 question flips on this (§5a). **Ask the user.**
- **Q60 does not protect in the bad world.** In the crowd ×1.68 world every Ŝ-following book loses (sf180_search). The right response there is *flat or fade*, not 60.
- **Others' variance also triples at 180.** A capped book makes us a low-variance team among high-variance ones. At Qmax 60 we *drop below 8th* with P ≈ 0.77, against 0.69 at 180 (W2 fixed-pool world), because the teams behind us with higher 60 MW means pass us. "Safe" is not safe for rank.
- **The crowd adapts within ~10–30 rounds** (`crowd_ramp.out`). Plan for the 180 MW crowd to arrive within the first ~5–15 minutes of the phase. We do not have hours of grace.
- **Monitoring power** (`paired_monitor.out`). Raw daily PnL needs ~1,650 days to detect 5k/day at 180 MW std. Paired against the field median it needs ~760. Neither fits in 480 rounds. Any "watch the PnL and react" plan is noise-chasing.

## 4. Evaluation errors and a better protocol

| issue | evidence | consequence |
|---|---|---|
| Day is the OOS unit, but regimes are the real unit | Online refit +606k (t 2.56) on Aug–Sep, −754k on 136 new days; extras KILL→KEEP on 74 days driven by 2 days; night off/on/off | NW day-t overstates evidence by roughly the number of days per regime. Effective n ≈ 4–6 blocks at 60 MW |
| Multiple testing | ~110 candidates, dev gate n_trials = 1 (t 1.65), Tier B z ≥ 2 | E[max z of 110 nulls] = √(2 ln 110) ≈ **3.07**. H13 (z 2.7, best of 7) and tilt3 are within noise |
| History leg in every tier | History is zero-crowd; leader factors flip sign hist vs live (C9 §7.7) | Tiers veto crowd- and size-related changes by construction, and admit history-overfit ones |
| Proxy vs re-clear | ev3 +90k proxy vs +16k re-clear; sf180 proxy predicts ~4k/day at Q60 ×1 vs live 2.2k | Proxy is ~2× optimistic at 60 MW. **All 180 MW numbers, including sf180's Qmax table, are proxy** |
| No reaction model | E3 freezes the other teams | The single most decisive parameter for 180 (crowd scaling) is untestable offline |
| Status quo never gated | The live book is the default and needs no evidence | Asymmetric burden: bad overlays survive, good changes are killed |
| Tier rules changed mid-session and overridden by the lead | Night-off deployed against its own Tier A/B | Tiers lose meaning |

**Proposed decision protocol for the remaining ~5 h.** It is short and enforceable.

1. **Unit = block, not day.** Split 60 MW live into 4 calendar blocks (Aug–Oct, Nov–Jan, Feb–Apr, May–Jun). A change must be ≥ 0 in **≥ 3 of 4 blocks** and have pooled re-clear t ≥ 2. Report ex-top-5.
2. **Evidence hierarchy:**
   1. live re-clear (E3);
   2. live observed-price replay (E4), side changes only;
   3. proxy (E5), screening only;
   4. history: sign check *only* for non-crowd, non-size features, and ignored for size and crowd questions.
3. **Multiplicity:** require shrink-Δ = Δ − 3.07·SE > 0 *or* the block test above. No more than **2 new candidates** before 07:00.
4. **Mechanism triggers, not PnL triggers, for in-phase switches** (§5b). PnL is only a catastrophe stop.
5. **Deploy windows:** the change may happen only at 03:00, 04:30 or 06:00 UTC, with one deployer and a round-id changelog. That turns each window into a clean before/after unit.
6. **Default is not "no change" for size.** The cap is a choice either way, so evaluate both arms with the same model (this report).

## 5. Recommendations

### (a) Before the 180 MW switch, and the Qmax position

**Model** (`qmax_sim.py`):
- Joint 10-day block bootstrap of the 21-team 60 MW daily panel (330 days). This keeps the 0.5–0.68 correlation with leaders and the regime runs.
- 120 more 60 MW rounds, then N = 480 rounds at 180.
- Our book: pnl = μ(Q) + (Q/60)·(X − μ60).
- Others: scaled like the field at 20→60 (mean ×1, std ×2.7).
- Starting totals are the dashboard totals.

The six worlds, μ(Q) in EUR/day:

| world | Q60 | Q120 | Q180 | prior |
|---|---|---|---|---|
| W0 linear (crowd ×1, live own-K ≈ 0) | 2,217 | 4,434 | 6,652 | 0.15 |
| W1 own impact K = 0.0195 on net, fill 0.76 | 2,217 | 2,975 | 2,273 | 0.20 |
| W1b K = 0.028 | 2,217 | 2,338 | 364 | 0.10 |
| W2 fixed pool (field's 20→60: mean flat) | 2,217 | 2,217 | 2,217 | 0.25 |
| W3 repeat *our* 20→60 (mean ×0.46) | 2,217 | 1,619 | 1,020 | 0.20 |
| W4 sf180 crowd ×1.68 (proxy, K .0195) | −1,800 | −5,300 | −10,500 | 0.10 |

Results, base configuration (2,000 sims each):

| world | Q | E[final] | sd | P(#1) | P(top-3) | P(top-5) | E[rank] |
|---|---|---|---|---|---|---|---|
| W0 | 60 / 120 / 180 | 2.88 / 3.93 / 5.01M | 0.8 / 1.5 / 2.2 | .002 / .011 / .115 | .02 / .09 / .33 | .06 / .27 / .56 | 10.8 / 7.8 / 5.5 |
| W1 | 60 / 120 / 180 | 2.87 / 3.23 / 2.92M | | | .02 / .03 / .04 | .07 / .10 / .11 | 10.6 / 10.0 / 11.1 |
| W1b | 60 / 120 / 180 | 2.87 / 2.93 / 1.96M | | | .01 / .01 / .01 | .05 / .07 / .04 | 10.9 / 10.9 / 13.6 |
| W2 | 60 / 120 / 180 | 2.88 / 2.84 / 2.87M | | | .01 / .01 / .03 | .05 / .05 / .12 | 10.9 / 11.0 / 11.0 |
| W3 | 60 / 120 / 180 | 2.85 / 2.54 / 2.31M | | | .02 / .01 / .02 | .06 / .04 / .07 | 10.8 / 11.8 / 12.7 |
| W4 | 60 / 120 / 180 | 0.93 / −0.70 / −3.26M | | | 0 | 0 | 16.4 / 19.4 / 20.7 |

Prior-weighted (`weights.out`):

| cap | E | P(top-5) | P(top-3) |
|---|---|---|---|
| Q60 | 2.68M | 5.3% | 1.5% |
| Q120 | 2.68M | 8.7% | 2.5% |
| Q180 | 2.38M | 15.3% | 7.0% |

Excluding W4: Q60 2.87M / 5.9%, Q120 3.05M / 9.7%, Q180 3.01M / 17.1%.

Robustness: the ranking holds with others' std ×1.5 instead of ×2.7, with N = 720, and with team means shrunk 50% to the field mean (`qmax_sim.out`).

**Is variance our friend?** Yes, for any top-k objective with k ≤ 5:
- We sit 265–315k behind #5 and 1.1M behind #1, with a worse mean than every team above us.
- On mean alone we fall further behind. Only variance gets us up.
- Q180 roughly triples P(top-5) and quadruples P(top-3) relative to Q60, in every world except W1b and W4.

It costs EV only in the worlds where our edge is already dead. **If the user's objective is "protect PnL / don't embarrass", Q120 is the EV-optimal choice** (ties Q60 on prior EV, best ex-W4).

**My position, in order of preference:**

1. **Conviction-shaped book.** Cap at 180 MW per product/side where |Ŝ| ≥ 15 and at 60 MW (or 0) where |Ŝ| < 15.
   - Rationale: low-|Ŝ| hours have zero live edge (38 EUR/day, t 0.04) but carry most of the variance and impact/crowd cost at 180 MW.
   - High-|Ŝ| hours are positive in 3/3 quarters.
   - Expected effect versus a flat Q180: same upside in W0, smaller loss in W1/W1b/W4 (impact cost is quadratic in size, and low-|Ŝ| hours are where cost exceeds edge first).
   - Confidence: medium. The threshold of 15 was read off C7's bucket table, which is a mild selection.
   - Validate before 03:00 by re-running `conviction_blocks.py` with thresholds 10/15/20 on the final Ŝ (not v2rb pre-shift ŝ) and requiring ≥ 3/4 blocks with lo ≤ 0. This is the C7 join, ~5 minutes.
   - This is a live order change, so it needs the user's yes.
2. **If only the existing `qmax60.diff` knob is available: QMAX = 120** for the first ~20 settled 180 MW rounds, then apply the §5b trigger.
   - Dominance argument: Q120 matches Q60 on prior EV and has 1.6× its P(top-5).
   - It halves the W4 damage of Q180 (−0.7M against −3.3M).
3. **Do not choose Q60 for the whole phase.** It has the lowest P(top-5) in 5 of 6 worlds, and in the one world it "wins" we lose anyway.

### (b) During the 180 MW phase (03:00–07:00 UTC)

**Monitor the mechanism, not the PnL.**
- Refresh `crowd_table.py` on released curves every ~10 settled rounds.
- Watch others' net·sign(Ŝ) in MW/h (60 MW baseline 363) and the hourly slope of spread on Ŝ (60 MW baseline 0.207; 20 MW 0.426).
- 24 hourly observations per day give a usable slope after ~5–10 days, which is minutes of real time.

**Pre-registered triggers.** These keep sf180's thresholds and add a flat arm.

| crowd others·sign(Ŝ) | slope | action |
|---|---|---|
| ≤ 1.3 × 363 | > 0.15 | lift to full 180 (or keep the conviction book) |
| 1.3–2 × 363 | — | stay at Q120 / conviction book |
| ≥ 2 × 363 | < 0.05 | **cut to 60 on |Ŝ| ≥ 15 and flat elsewhere** (W4-type world: Q60 alone still bleeds) |

**Catastrophe stop only:** (us − field median) cumulative < −3·sd·√n after ≥ 40 rounds triggers a cut to Q60. Do not act on anything less: power is ~760 days for 5k/day.

**What not to do:** no overlay flips during the phase. Every overlay KILL/KEEP has t < 2.5 and is regime-dependent, and at 180 MW a single flip day costs about −40k to −130k.

### (c) Process

1. Write down the objective (which rank) before 03:00. It decides the cap.
2. One deployer, the three fixed deploy windows above, and a changelog with round ids.
3. Adopt the §4 block protocol and the 3.07 multiplicity bar. Re-label "KILL at t ∈ (−1, 1)" as "UNPOWERED".
4. Spend remaining research time on mechanism measurements (crowd volume at 180, slope), not on new overlays.

## 6. What we got right (keep)

- The v2 structural Ŝ is a real signal at 20 MW: t 4.9, rank #1, 12.6 EUR/MWh. High-|Ŝ| hours still pay at 60 MW (3.1k/day, positive 3/3 quarters).
- **Fill-is-deterministic insight and the re-clear engine.** The engine reproduces 17,544 historical hours exactly and live DA within 0.28 EUR. It is the best tool we have.
- **Honest FINDINGS ledger with retractions.** The reversals are visible *because* they were logged.
- sf180_search's world-scenario framing and **pre-registered crowd trigger**. This report extends it, it does not replace it.
- **Solar-geometry rollback** (placebo-tested) and the **wrong-side-fix KILL on fresh data**. Both were correct out-of-sample calls.

**Caveats on this report:**
- World priors are my judgement.
- The others-scaling (mean ×1, std ×2.7) copies the 20→60 analogue.
- W4 uses sf180 proxy numbers without the ~2× proxy optimism correction, so it is conservative for Q180.
- The panel ends sim 06-26, about 1–2 h before now.
- The conviction split uses v2rb pre-shift ŝ on 73% of rows.
