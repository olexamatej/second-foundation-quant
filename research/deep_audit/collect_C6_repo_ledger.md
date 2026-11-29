# C6 — Repo ledger (written record of SF hackathon research and live strategy)

Collector: C6. Read-only extraction from /home/dev/projects/personal/second-foundation-quant, state at 2026-11-29 (early UTC).
Sources read in full: FINDINGS.md (799 lines), research/README.md, pitfalls.md, crowd.md, impact.md, live_impact.md, live_monitor.md, SETUP_DECISIONS.md, GLOSSARY.md, docs/IDEA_MENU.md, AGENTS.md (ship gate), bot/strategy.py git history (20 commits), and selected research/* READMEs (live60_diag, sf_breaks, sf_stage1_refit, sf60_a2, sf60_a4, hour_block, evening_flip, capture_gap, crowd180, sf_conf_size).
Sources only skimmed or grep-summarised: ~128 research/* dirs (one-line verdict by grep of README/REPORT; see section 2 "verdict source" column), discovery.md, dataset_analysis.md, HACKATHON_DEEP_RESEARCH.md.
Limits: ~20 dirs have no .md (aggr, decide_drift, drift_fix, edge, krejzac, lag1, lag1_audit, lag1m, lead_corr_now, overlay, sizing, solar180, solar_geom, solar_live, spring_check, twoside, why_live, sf180_levers, sf_ideas, sf_r3_l1, sf_r6_180, sf_shadow, sf60_diag, …). Their verdicts are taken from FINDINGS cross-references only, or are marked "not verified".
All times UTC unless stated. Dates 28–29 Nov 2026 for the live commits. (Several research READMEs refer to the simulated market's own calendar, 2025-01..2026-04, as "live days"; this is the sim's delivery-day clock, not the wall clock.)

---

## 1. Live strategy evolution (bot/strategy.py)

| Time (UTC) | Commit | Strategy label | What changed | Why | Evidence cited | Later outcome |
|---|---|---|---|---|---|---|
| 28 Nov 19:07 | 8214e32 | v0 | Live order writer; hot-reloaded hourly-spread strategy: sign of 60-day hourly mean spread, \|t\|≥3, cap/floor prices | First order writer | v0 KEEP, +412/d @20 MW (in-sample on rule choice) | Kept as rollback target only |
| 19:37 | dcb5045 | v2 | Switch to v2: structural ridge Ŝ + sizing \|Ŝ\|/(2K) + limit prices; v0 kept as rollback; PnL monitor | v2 passed gate | Gate @20 MW: 30d 27.1k, 90d 449k; with feeds 54k/559k, Sharpe 8.4; sim live +95.6k in 9 days, rank 2/21 | Became base of everything after |
| 19:42 | e9b20f9 | v2 | Fallback-loop guard | Ops | — | — |
| 20:26 | e943c81 | v2r | Lag-1 overlay: γ0+γ1·mean spread of D−1 00–11 UTC; falls back to v2 if morning missing | Oracle suite: v2r 40,614/d vs v2 37,136/d | Oracle per-parts suite (26.3% vs 24.1% capture) | Kept ON throughout; no_lag1 KILL (−1,037/d, t −1.95); sf_r3 "keep lag1 ON". Lag-1 is also what the crowd trades (corr(Ŝ, others' flow) 0.69–0.81) |
| 20:32 | d37d184 | v2rd | DA-bias-adjusted limit prices (D̂) | Limit price = D̂ + 0.25·Ŝ | impact.md limit rule (+21% vs cap/floor) | no_dhat t 0.6/0.75, so kept |
| 20:36 | 7e06166 | v2rb | EWMA drift shift on Ŝ (k=0.5, hl 10d, cap 15) | Regime drift in spread level | tiebreak/decide_drift | Kept; drift k 1.0 replay +891/d t 1.10 (live60_diag) not adopted |
| 20:43 | 56839d7 | v2rb | Hardening: warm on swap, v0 resubmit on 422, persist Ŝ store, no-D̂ rollback | Ops/robustness | — | — |
| 20:56 | 82292fa | v2rs | Half of each book at +20 EUR (split ladder, 10 orders/side at 60/180 MW) | Tiebreak over 48 live days | v2rs−v2rb t 1.84/1.92 at 60/180 MW (NOT ≥2.5); no_dhat t 0.6/0.75; reverted unsanctioned no-D̂ swaps | Kept. live60_diag shows binary sizing (ladder saturates at \|Ŝ\|≈2.3). The aggression is not separately gated |
| 21:51 | 8dab5a8 | …-fuel | Fuel limits ON (operator-directed) | Operator ask | +423/d, t 1.41 vs req 1.68, FAIL/NOISE | Turned OFF 23:10 |
| 22:03 | 7378c1f | v2rs-fuel-trailing-kguard | Label (kguard = SF_V2RB_K) | — | — | — |
| 22:11 | 483dbfc | nosolar | Solar geometry OFF | solar_live_eval ROLLBACK | corr −0.002, flip hit 36.6%, Δ −473/d @20 MW (t −1.72), −1,058/d @60 | Stays OFF |
| 22:22 | 0360066 | +wind-level | Wind-level overlay ON | live eval | +899/d, t 2.77, 23 settled dates (live-only) | Turned OFF 23:25 (see below) |
| 22:51 | d8beb44 | +thermal-nuc | Nuclear merit overlay ON | 550-day re-clear | +224/+713/+2,190 per day at 20/60/180 MW, t≈3.0–3.4, flip hit 72.3%, placebo −153k | **Still live.** Later thermal-nuc-attrib: archive +669/d (t 3.22) but live −90/d (t −1.05), KILL as live-validated edge; NUC delay real (58%) but unpredictable (AUC 0.587, CI 0.46–0.72); removal also KILL (−779/d @60, −2,050/d @180, t −3.16/−3.11). live60_diag: skill fell with overlays (v2rs 16.7k/d hit 0.61 → +thermal 3.8k hit 0.50). Unresolved |
| 23:10 | c8a9c04 | −fuel | FUEL_LIMITS OFF | Archive 180 MW −802/d t −2.44; live −169/d over 27 d | fuel_limits_check: TURN OFF | Stays OFF |
| 23:25 | 6a4961d | −wind-level | WIND_LEVEL OFF | Archive −261/d (t −1.59); live 60 MW +29k without it | sf60_diag; wind-level live +658/d t 2.13 vs archive negative → HOLD | Stays OFF. Live-vs-archive disagreement. Hindsight wind veto +315/d archive, +184/d live (not deployable) |
| 23:28 | ac02c3d | — | Record nuclear forecasts (no policy change) | Data for later | — | — |
| 29 Nov 00:11 | 1051662 | night-off | Night 00–05 UTC off at 60 MW | 60 MW proxy: off 00–05 +2.5k/d, t 2.50 | History at 20 MW positive for the night block | **Reverted 00:22** (est. −70k live, hit 0.58 in winter) |
| 00:22 | 6603dbe | — | Revert night-off | Complete data to 02-10: night proxy −406k, t −2.36, 62% losing nights | | |
| 00:29 | fdf9756 | H13 | +20 → +10 when \|Ŝ\|<13 (SF_V2RS_WEAK_S=0 disables) | Tier B | Re-clear 60 MW +426/d t 2.41; history +105/d t 1.38; z≈2.7; source sf_re_re6 (PAS: half moved passive +701–1437/d, t 1.57–2.18) | Live |
| 00:50 | e43a749 | …-h13-nonight | NIGHT_OFF_UTC re-enabled **on the lead's decision**; 180 orders per round | Lead call | Fails Tier A/B: 550-day history t −4.1 against a night cut (block earns at 20 MW); at 60 MW t 2.34–2.72, at 20 MW −0.33 to −1.76; replay to 2026-04-06 night block −179k (t −1.15); live saving est. ~+0.7k/d | Live at time of collection. A regime-dependent switch. Flip-flop: deploy → revert → redeploy in 40 min |

Newest commits (research, no live change): 278a081 rivals_60 (N_sell~1.2, N_buy~2, P(adapt)~0.8; dashboard down since 00:59); 108d980 sf_r6_pv KILL; b2be993 sf_r6_un KILL (live t −1.1, hist t −4.6); d67d7ca sf_r6_th KILL; 911ab7e load_cal KILL; 07416a7 edge deadzone KILL; 151c208 audit of which KILLs depend on the no-extras panel; 3886f7b thermal_live extras supported (+7.5k/d, t 2.69); 4bc057a sf_crowd_fade fails Tier L. 343 commits in the repo in total.

Net: the live chain is v2 → +lag1 → +D̂ bias → +drift → +ladder(+20) → +H13 → +thermal-nuc → +night-off. Kept after live exposure: lag1, drift, ladder, thermal-nuc, night-off, H13. Added then removed within ~1.5 h: fuel, wind-level, solar. Core Ŝ ridges frozen on 2023–24 history.

---

## 2. Hypothesis ledger (by theme)

Format: topic — verdict — key number — evaluation method [source]. "V?" = verdict taken from grep summary, not verified in the full README.

### 2.1 Forecast model Ŝ
- v0 hour-mean sign — KEEP — +412/d @20 MW — in-sample rule choice [FINDINGS]
- struct-all-v2 — PROMOTE — gate 30d 27.1k/90d 449k; walk-forward struct_all 35.4k/d gross, 19.4k/d net @180 MW, t 5.3 (641 d) — zero-team history walk-forward [README]
- Oracle per-parts suite — INFO — v2 37,136/d vs ceiling 154,314/d (24.1%); v2r 26.3%. Lacks: wind 51.4%, direction, solar, load, Q1 calm, execution, negative-spread asymmetry
- lag1 overlay (v2r) — KEEP; no_lag1 KILL (−1,037/d, t −1.95); lag1_audit/lag1m (no md; V? ); sf_r3 keep ON
- direct-ridge-shape — HOLD (full branch only 7/210 days); v2-fallback variant KILL (t 0.05)
- sf60_a2 LightGBM — KILL — standalone t −2.85 on history; blends flat; stack live t 1.7 is live-only and contradicts history
- sf60_a4 midday solar overlay — KILL — history t 2.6–2.9, live 0.0–0.3, ex-top-5 negative; morn_err1 corr flips sign by quarter
- load-cal-daytype → load-cal-grid — HOLD → KILL — archive +145.8 t 1.78 but top-5 driven; placebo 18%; live NOISE
- load-solar-anom — HOLD → KILL — live +2,443/d t 2.27 but hist 180 MW t 0.71; gain Aug–Sep only; Tier B z 1.52
- solar geometry — rolled back — live −473/d t −1.72
- sf_r6_pv provider skill tilt — KILL; sf_r6_un uncertainty size cut — KILL (live t −1.1, hist −4.6); sf_r6_th thermal scale-up — KILL
- sf_conf_size — no Tier A/B pass — best C6 adapt28 z 1.17; main finding: late live (07-31+) Ŝ hit 0.48–0.52, corr 0.03–0.06 vs hist 0.60/0.30; only ag_sstr (structural part agrees with final sign) separates good from bad hours and its value flips sign by regime
- sf_breaks — INFO — no single component broke in July; spread regime changed (Apr–Jun 58–62% negative hours, Jul–Oct 46–54%); shape corr 0.14–0.23 → ~0; wind error share 0.37 is the ceiling; oracle wind lifts hit 0.48 → 0.71
- sf_factor_atlas, sf_leaders_q1 (opposite-sign factors hist vs live), sf_oos_adaptive (DON'T DEPLOY), sf_r2_fc/k1/k2/tl, sf_r4_br/cr, sf_r5_nh — no pass (V?)
- resid, season_prior (HOLD), sf_weekend, shadow_eval — KILL/HOLD (V?)
- wsf_oos_latest — KILL every arm
- v3 (weekend×hour, dow) — never committed; gate "running" per README (outcome unknown)

### 2.2 Sizing
- sizing rule q=min(cap,\|Ŝ\|/2K), K 0.028 — adopted; size-k-180 (K'=0.05) KILL (history negative in all six cells, live best t 1.88; dump matched 41.8% of live hours); size_k KILL
- own_impact: cap trims 150/120 and frac 0.75 KILL; frac 0.25 HOLD
- sf_conf_size / sf_r6_un / conf-size — KILL (see above)
- capture_gap conf10 HOLD; skip<T> KILL; edge-deadzone KILL (all T lose; T=15 −2,099/d t −2.76); sf60_deadband FAIL
- live60_diag — sizing is binary (ladder saturates at \|Ŝ\|≈2.3); "sizing is not the cause"
- loss-veto / loss_veto — KILL (no feature clears Bonferroni; max \|ρ\| 0.09)
- Kelly/vol-targeting/drawdown throttle — not found (see section 3)

### 2.3 Crowd / impact
- DA impact K_DA 0.0087 (history); live 0.0041–0.0088; live_impact: K_DA R 0.9–1.0, K_real +0.0016±0.0030 at 20 MW, −0.0205±0.0021 at 60 MW, pooled −0.0149 → verdict C keep 0.0195 [live_impact.md]
- crowd flow: mean +37 MW, sd 80; OOS R² +0.12; v2+crowd replay loses 1.8k–14.8k/d (Ŝ was biased −21 live); verdict don't deploy [crowd.md]
- crowd-adapt phase 2 — seasonal_k=2 HOLD (+408/d t 1.14), agg_off=8 HOLD; many crowd_cost/k_mult/passive_ladder/night_damp KILL; crowd-adapt-round2 KILL (165 live days); crowd-aware recalibration KILL (−5,223 vs +440/d)
- crowd180, crowd_hours, crowd_live — KILL at 180 MW (mech DA shift 0.0081–0.0086/MW; realised beyond DA ambiguous 0..0.015)
- impact180 — ~83% of slope is crowd impact (V?)
- sf_crowd_fade — fails Tier L, loses on fresh block; sf_uncrowded (V?)
- twin flow ~17 MW on our side (not a copy)
- rivals_60 — N_sell~1.2, N_buy~2, P(adapt)~0.8 (estimate); rival_proxy (risky months = one-sided sell months)
- "crowd-eats-edge at 60 MW" — indirect only; direct tests null; Ŝ_eff killed [memory]

### 2.4 Timing / hour blocks
- night block saga — see section 1 (flip-flop). 550-d history t −4.1 against a cut; 60 MW proxy mixed; replay to 2026-04-06 −179k (t −1.15)
- hour_block lag-1/drift per block — DON'T SHIP (best \|t\| 1.9; side flips 3–6% of hours, 43–58% right)
- evening_flip — DON'T SHIP (history skip −4.96M t −4.66; live window 19 days, chosen after seeing the loss)
- sf_breaks trade only 08–16 UTC — proxy: Jul–Aug +162k t 0.7 vs other hours −243k t −1.2 (INFO; not shipped)
- sf60_a4 midday solar — KILL
- capture_gap by |Ŝ|: edge only exists from |Ŝ|≥20 (capture 60–78%); below 20 hit 0.54–0.58

### 2.5 Leaders / reverse engineering
- leaders60 — gap = skill of Ŝ (day direction) + regime + noise; our net sign matches the realised side 46% on one-sided days; pairwise vs leaders not significant (aLLMonds t −1.57, gex −1.33, Els −0.96)
- gap-to-leaders FINDINGS L279–302: rank 7/21 at 01-16 (1,187k vs gex 2,003k); fix table all fail except night gate (not deployed then)
- orders_decode / orders_exploit — KILL (strategy edits from decoded orders)
- sf_leaders_q1 (opposite-sign factors hist vs live), sf_leaders_q4, sf_losses_q4, sf60_leaders, sf60_lead, lead_corr_now — no pass (V?)
- sf_re_re1: we are the most long-exposed among top teams; gap mostly from short-market days
- hetzner-spread-blend-live — KILL (second order writer)

### 2.6 Regime / refit
- Online refit family — MetaCentrum fixed-price replay +613k on Aug–Sep; then KILL on all local panels (archive −2k to −6.5k/d; 2025-11-22..2026-04-06 all arms −52k to −786k). Aug–Sep 2025 recurring in-sample regime
- sf_stage1_refit — FAIL (Oct+ +235k t 0.89, ex5 −115k; Mar–Jul −1,084k t −2.16)
- sf60_refit, refit2, live_recal, sf60_level, sf_search_level — FAIL/KILL
- sf_re_re2 regimes short, detectors fail; re3–re5 FAIL; re6 PAS (source of H13); re7 (V?)
- sf_breaks — see 2.1. sf_oos_adaptive DON'T DEPLOY
- Regime HMM/Kalman — not found

### 2.7 Execution / limits
- limit price DA_hat+0.25·ŝ — +21% vs cap/floor (history); cap/floor taker in a herd −13.7M vs +1.0M (estimate, DA0 idealised)
- v2rs ladder +20 — tiebreak t 1.84/1.92 (below the 2.5 gate); H13 weak-|Ŝ| +10 (Tier B)
- capture_gap: 33% capture; wrong side 51% of gap, adverse fill 34%, unfilled 14%, size 2%; limits net +12k; fill 83%/73% right/wrong side
- aggression: sf-aggr-limits rejected (ref); passive_ladder KILL; sf60_fills (H13 source)
- fuel limits — ON then OFF (see section 1)
- feed-fetch latency — p50 0.28 s, max 2.42 s vs 6.0 s cap; 0 errors; live failure rate unmeasured
- live_monitor kill switch — rule z over last 20 v2 rounds, z_crit −3.35/−3.60/−3.85 (later v2rd −3.25/−3.55/−3.80); detects only gross failure (detection of edge→v0 within 40 rounds 7–34%); reference config is v2rd and not updated for later overlays
- replay-panel-fidelity: side agreement 0.856 → 0.967; fill agreement 0.91–0.94 from 2025-08; limit-faithful only from 2025-08

### 2.8 Data feeds (wind / thermal / solar / load / nuclear / fuel)
- wind: wind-shortfall-veto KILL; wind-shortfall-sell-flip KILL (0 flagged hours at P≥0.70; AUC 0.47/0.50); wind-overshoot-buy-screen KILL (12/0 flagged; AUC 0.54/0.47; reference drifted); wind-vintage-coverage HOLD (0/696 pairs); wind-ramp-timing KILL (t −0.88; live arm uninformative, 3/306 days differ); wind-native-timing KILL (t −1.00); wind-revision-agreement-mw KILL (t −1.37); wind-revision-value HOLD (t −1.76); wind-revision-daily HOLD (RMS 1931→1945, t −0.41); wind-early-max KILL (t −0.60); wind-nonlinear-tail KILL (t −0.85), margin HOLD; wind-provider-envelope HOLD (convex blends RMSE ≥1,632 vs 2,640; actual above max of providers 78.6% of the floor); wind post-rollout refresh KILL (−3,917/d t −2.50); wind-level ON→OFF (HOLD); cand180 channel-wind KILL (−99/d t −1.03)
- thermal: thermal-merit-nuc KEEP (550 d re-clear); thermal-nuc-attrib KILL as live-validated; nuc-delay-predictability KILL (AUC 0.587); thermal-nuc-pinned KILL of removal; thermal-nuc-oct-receipt and writer HOLD (reconstructed books miss accepted revisions; the VM-only "nolag1" writer state from Oct 9); thermal_feeds KILL re-weighting / HOLD returning_outage×1.5; thermal_live_attrib KILL; thermal_nuc_delay KILL; sf_r6_th KILL
- solar: solar geometry rolled back; sf60_a4 KILL; solar180/solar_geom/solar_live (no md)
- load: load-cal-grid KILL; load-solar-anom KILL
- fuel: fuel trailing-edge KILL/OFF; fuel_limits_check TURN OFF
- da-ref-live / da-ref-coef KILL (+20.6/d t 1.18; +35.5/d t 0.92; 6–8 of 307 days change)
- curve input verification — "KEEP" relabelled HOLD
- extras (provider/notices extras in replay) — extras-onoff KILL, superseded by KEEP extras on 74 fresh days (Feb 10–Apr 24 2026): B−C +7,486/d t 2.69 (ex-top-3 +3,950 t 2.16), replay corr 0.95 with actual PnL; pooled 451 days +1,194 t 1.61; top 2 days ≈ 226k of 554k
- replay-fallback-audit — morning prices nofeeds−market +1,467/d t 1.90; feeds+overlay −127; overlay −86 (t −1.00); extras −41 (t −0.06); a code-drift correction required (code_sha256 must be equal across arms)
- fallback-kill-audit — HOLD (which KILLs depend on the no-extras panel; see section 4)

---

## 3. Counts by theme and coverage gaps

Counts are my approximate tally of the entries above (dirs/FINDINGS entries with a recorded verdict; "no-pass/FAIL/DON'T SHIP" counted as KILL; INFO and unverified (V?) rows excluded). They are approximate: ±3 per theme, because FINDINGS contains duplicated blocks and several dirs map to one entry.

| Theme | PASS/KEEP/PROMOTE | HOLD | KILL/FAIL/DON'T SHIP | Notes |
|---|---|---|---|---|
| Forecast Ŝ | 3 (v2, lag1, v0-as-rollback) | 4 | ~15 | Only the original ridge and the lag-1 overlay passed; everything since is rejected |
| Sizing | 1 (K rule) | 3 | ~7 | |
| Crowd / impact | 2 (K_DA, impact measurement; both measurements, not strategies) | 3 | ~10 | No crowd-aware strategy has passed |
| Timing / hour blocks | 0 clean | 0 | ~4 | The one deployed change (night-off) fails the history tiers |
| Leaders / reverse eng. | 0 | 0 | ~6 | Diagnostics only |
| Regime / refit | 0 | 1 | ~10 | Aug–Sep in-sample artefact |
| Execution / limits | 2 (limit prices, ladder/H13 at Tier B) | 2 | ~6 | Ladder +20 tiebreak t≈1.9 |
| Data feeds | 3 (thermal-nuc 550 d; extras; fuel/wind OFF) | ~10 | ~20 | Most numerous theme; wind alone has ~15 entries and no pass |

Totals ≈ 11 pass, ~23 HOLD, ~78 KILL.

### Themes in docs/IDEA_MENU.md with no or minimal exploration in the ledger
- Not found at all: Kalman level+velocity filter; censored likelihood (nuance: fills/limits studied empirically, not via a censored-likelihood model); regime HMM (sf_re_re2 tried simple detectors only); vol-scaled sizing; drawdown throttle / PnL-based risk throttle (live_monitor is rollback only, and G1 risk_penalty = 0); Kelly/HRP; stat-arb / cross-sectional across hours or products (every model is per hour; "product" dimension unused); options/futures/basis; event-driven trading beyond nuclear delay; optimal execution scheduling (Almgren–Chriss) across the ladder (ladder is a fixed 2-level split); LOB/HFT; sign-reversal placebo applied consistently (used for thermal-nuc and load-cal, not systematic); plateau ±30% checks.
- Lightly explored: ML model class (one LightGBM run, KILL); purged CV/target engineering (nothing found; all evaluation is walk-forward/dev-select-holdout); adversarial live exchange (rivals_60, orders_decode only); commodity/fuel features (thermal costs: fuel limits tested and reversed; "komodity spread nevysvětlují" R² 0.004 in discovery); intraday/within-day shape (hour_block, evening_flip: KILL).
- SETUP_DECISIONS.md open items: G2 alpha, G3 binding checks, G4 rare events, G5 champion chain, G6 winner's curse, B1 select budget, H1/H2 holdout, P1 — empty/undecided. Gate logic exists in code but not as recorded policy.

---

## 4. Recorded pitfalls and evaluation rules

Pitfalls (research/pitfalls.md, 13): two order writers (Hetzner spread_blend vs ours); bot dies with the agent shell (use systemd-run); the key belongs to one thread; hot-reload of a broken strategy.py gives an empty book; backtest.py has no self-impact; v0 +412 vs +364 in-sample; history is zero-team (no crowd); self-impact on realised; cap/floor price-taker in a herd (−13.7M vs +1.0M); forecast error ex ante unpredictable (OOS R² 0–0.04); UTC vs local hours; /tmp scripts vanish; note-mcp save_note overwrites. Memory adds: VM down since 2026-11-28 23:50 UTC, local sf-bot is the only writer.

Evaluation rules:
- Gate zones: dev / select / holdout; Newey-West t vs req (~1.65–1.70), bootstrap p5, trimmed Δ, MDE, tried #N and shrink_Δ (winner's curse), [IDENTICAL] flag-off parity, causality probe, drop-top-5 days.
- Tier A: history t≥2 and live not worse, ex-top-5>0 (strict, for big changes).
- Tier B: combined z=(t_hist+t_live)/√2 ≥ 2 (small tweaks; H13 z≈2.7 passed this way).
- Tier L: live-only evidence, strict on held-out halves at all three K_self (K 0.0087/0.02/0.028). sf_crowd_fade fails Tier L.
- AGENTS.md ship gate: live paired t≥2.5 on fresh data, re-cleared with `bot/impact.clear_with_order` at all three K, ex-top-5, months +/−.
- Observed-price replay does not re-clear. Re-clear uses released curves plus self-impact. Fixed-price proxy q=clip(Ŝ/0.039), pnl = q·spread − 0.02q², no engine; used by most sf60_* and sf_r* studies.
- Gate D−1 caveat: at D's gate only D−1 hours 00–11 UTC are settled (so evening/overnight lag-1 uses stale data).
- Panels: market_historical (549 d, zero-team, tuned era, sign check only); market_full (archive+live; briefs carry no `_forecasts`/`_notices` → no-extras fallback); live_market; thermal_live_full (feeds+same-poll D−1 morning); thermal_live_nofeeds; fixed-price proxy.
- Replay-panel audit (fallback-kill-audit / 151c208): HOLD on the question "which KILLs depend on the no-extras replay panel". Result recorded: extras matter (on 74 fresh days +7,486/d, t 2.69) so KILLs run on market_full may have been evaluated without extras. The full list of affected KILLs is in FINDINGS L719–723 (read at a skim level; I have not independently enumerated which individual KILLs are affected).
- code_sha256 must be equal across arms; fingerprint equality is not an integrity check (replay-fallback-audit lesson).
- Aug–Sep 2025 is a recurring in-sample regime that creates false positives (online refit +613k, load-solar-anom, wind-level).
- Never propose reversing a knob (lag1) on a recent window/proxy; check prior paired tests first [memory].
- Memory-recorded process rules: no live order-writing change without explicit user OK; data tests across regimes first; on bad results search fix candidates, don't pile up KILLs.

---

## 5. Collector notes (my views, not extraction)

1. Of ~110 recorded verdicts, ~11 passed. All passes are in the original v2 pipeline or tiny tweaks; none of the ~78 KILLs produced an improvement. Either the base model is near a local optimum, or the test setup is too weak to find anything. The record never separates the two (MDE is rarely compared to effect size).
2. The live evidence (hit 0.48–0.52 late live; corr 0.03–0.06) says Ŝ has little skill since ~July 2025 sim-time, while history says 0.60/0.30. sf_breaks, sf_conf_size and live60_diag all independently say this. No hypothesis in the ledger targets "the model's skill itself changed" except the failed refit family.
3. The deployed vs. gated mismatch: thermal-nuc remains live although its live-validated edge was KILLed; night-off is live although it fails Tier A/B on 550 days; ladder +20 passed at t≈1.9, below the 2.5 AGENTS gate. Decisions by the lead override the tiers repeatedly.
4. Flip-flops in the live chain (wind-level, fuel, night-off, solar) were each decided on one panel (live-only or archive-only) and reversed once the other panel was run; the deployment preceded the cross-panel check.
5. Most KILLs are on the proxy (q=clip(Ŝ/0.039)) or on the no-extras replay panel. The record documents that extras flip some conclusions (t 2.69 on 74 days, driven by 2 days) but no complete re-run of the KILLs on the extras panel is recorded.
6. History is zero-team and the live market has a crowd trading the same lag-1 signal (corr 0.69–0.81). 60 MW K_real is −0.0205 (full physics). Every history-based tier therefore evaluates a world without the crowd; the crowd-conditioned tests that exist are all null or killed.
7. Themes never touched: risk throttle / drawdown control, vol-scaling, Kalman/HMM, cross-hour or cross-product structure, a second signal family (everything is the imbalance-error signal), and non-ridge model classes beyond one LightGBM.
8. Many wind entries (~15) test small variants of the same idea with t between −0.4 and −1.8; 0 passed. The provider-envelope result (actual exceeds the max of all providers 78.6% of the floor) suggests that the information is not in the provider set; the ledger does not state this as a conclusion.
9. Several verdicts are on very few exposed events (direct-ridge 7/210 days; wind-flip 0 flagged hours; ramp-timing 3/306 days differ; nuc-delay 43 events). These are "inconclusive for power" but are listed as KILL in the log.
10. Coverage caveat: this ledger is dense on FINDINGS.md but thin on ~20 no-md dirs and on discovery.md/dataset_analysis.md/HACKATHON_DEEP_RESEARCH.md (skimmed only). PASS/HOLD/KILL counts are approximate.
