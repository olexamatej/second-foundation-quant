# C9 collector: how candidates are actually evaluated (2026-11-29)

Read-only collection. Paths are relative to `/home/dev/projects/personal/second-foundation-quant`. Facts come first. My own views are only in "Collector notes" at the end.
Not done within the time box: I did not read every `research/*/README.md`. Counts below come from grep and are marked approximate.

## 1. Evaluation modes: how a candidate's PnL is computed

There are five different PnL engines in the repo. A candidate's number depends on which one produced it.

| id | engine | file:line | fill model | self-impact | other teams |
|---|---|---|---|---|---|
| E1 | History fixed-price backtest | `bot/backtest.py:94-102`, `:116-142` | buy fills if `DA<=limit`, sell if `DA>=limit`; PnL = ±MW×(realised−DA) | none (docstring `:13-14` says optimistic at 60/180 MW) | none (zero-team 2023–24) |
| E2 | History re-clear | `bot/_v2_backtest.py:28-62`, `:65-97` | all orders inserted into the hour's historical step curves, auction re-cleared, pro-rata at the margin | DA' = DA + (p−base) (`:90`); realised' = realised − 0.0195×net (`:91`, `REALISED_K_IMBALANCE` from `bot/impact.py:195`) | none (zero-team curves) |
| E3 | Live re-clear | `bot/impact.clear_with_order` (`bot/impact.py:53-95`); `bot/_v2_backtest.clear_book` re-used on live curves, e.g. `research/sf_r6_pv/README.md:19` | same as E2 but on captured live curves, with our logged orders subtracted ("base curve = released curve minus our logged orders") | DA moves through the re-clear; realised' = realised − K·(net_alt − net_act) for K ∈ {0.0087, 0.02, 0.028} | present as static curve content; they do not react to the candidate (see §5) |
| E4 | Live "observed-price" replay (harness) | `sf_harness/problems/live_market.py:30-34` (`orders_at_market`), `market_eval.py` | filled iff limit crosses the RECORDED live DA; PnL = energy×(settlement−DA), both recorded | none; DA and settlement stay as observed (`FINDINGS.md:44`, "fixed-price scorer isolates order selection from auction price impact") | present in the recorded prices; frozen |
| E5 | Proxy book | e.g. `research/sf_r6_pv/README.md:31` (`sign(Ŝ)·60 MW·spread`), `FINDINGS.md:~210` (`q = clip(S-hat/(2·0.0195), ±60)`, PnL = q·(S + K·own − K·q)) | assumes every order fills; linear K cost | linear K | none or linear K |

Plus (a) actual live PnL: `runs/live/pnl.jsonl` (VM, now unreachable) and `api/agent/v1/teams?days=all` published daily PnL (`FINDINGS.md:711`, used as a corroboration).

Which research uses which:
- E1/E2 history: `bot/backtest.py`, `bot/_v2_backtest.py`, `bot/_v1_backtest.py`; the 550-day "history t" in tier checks (`research/sf60_h*`, `research/sf_r6_*`).
- E3: `research/sf_r*/` (r2_tl, r3_sh, r4_br, r5_nh, r6_pv, r6_th), `sf_conf_size`, `sf60_fills`, `sf_crowd_fade`. The AGENTS gate requires it (`CLAUDE.md`, "Evaluation gate": "re-cleared on the live curves with `bot/impact.clear_with_order`").
- E4: every `market_full` / `live_market` run in the harness: about 60 `market_full` + 26 `live_market` runs (`FINDINGS.md:561`), `thermal_live_*`, `sf_harness/problems/*.py`.
- E5: `research/sf60_diag`, `sf60_h6`, `research/sf180_search`, `sf_r6_pv` (history leg), `sf_search_level` (engine value if available, otherwise proxy; `research/sf_search_level/README.md:27`).

Harness mechanics:
- `sf_harness/problems/market_eval.py:1-50`: two datasets, `market_historical` (archive only) and `market_full` (archive plus all complete settled live days from `live.sqlite3`). The strategy sees `Gate(brief, spreads)`. `DEFAULT_LIMIT_MW = 60`, `DEFAULT_PRICE_CAP = 1200` (`:41-44`).
- `sf_harness/evaluator.py:312-460`: zones dev / select / holdout. Dev is free, select has 10 queries, holdout has 2 and is locked (`CLAUDE.md`). Dev uses `n_trials=1` and shows winner's curse only through `shrink_Δ` (`evaluator.py:440-455`). Select uses Bonferroni over every select query spent.
- Causality probe: `sf_harness/evaluator.py:133-215` (`perturb_future`, `verify_causality`). It perturbs future rows and compares predictions. It is on by default and mandatory for select and holdout.
- `sf_harness/strategies/robust.py:15-36` (`causal_fill`): forward fill from train into test, train median before the first observation, target rows after the last label stay NaN. `:38-60` (`walk_forward`): refit per block of `every` rows using train plus all test rows strictly before the block whose target is known.

## 2. The "no-extras replay panel" audit (git log and FINDINGS)

Commit `151c208` "docs(findings): audit which KILLs depend on the no-extras replay panel". Entry `FINDINGS.md:719-723` (HOLD fallback-kill-audit), built on `replay-fallback-audit` (`:560-574`, `:622-623`, `:644-647`), `feeds-parity` (`:641`, `:701-702`, `:717`) and `extras-overlay-live-extension` (`:680-684`, `:708-714`).

Mechanism (`FINDINGS.md:561`): captured briefs (`api/agent/v1/rounds/{id}`) carry `outlook` only, with no `_forecasts`/`_notices`. So `market_full` and `live_market` replays without feed attachment run the no-extras (fallback v2) model, and the overlay is inert. They do not run the model production runs. Also `market_full` lacks the same-poll D-1 morning settlements.

Numbers, all on the same 377 live days 2025-01-01..2026-02-09 unless noted:
- Fallback `market_full` 1,990–2,057 EUR/day vs nofeeds 3,457 vs feeds+morning 3,262–3,330 (`:562`, `:570`, `:645`).
- Same-code matrix (code_sha256 `0fa4717e7d56`, `:645-647`): morning prices (nofeeds − market) +1,467 (t 1.90); feeds+overlay −127 (t −0.18); overlay −86 (t −1.00); extras B−C −41 (t −0.06). Total +1,340 (t 1.27).
- An earlier cross-panel decomposition (+1,400 / −195 / −90 / −105) was confounded by code drift (arms used different code_sha256 because teammates pushed `bot/` changes between submits, `:622-623`). It was retracted and then re-confirmed on a same-code matrix (`:644`).
- `feeds-parity` (`:641`, `:701-702`): attaching feeds changes 303/307 days, raw Δ +558.8, t 0.79 (NOISE, MDE 1,755). Side agreement with settled positions 0.858→0.936 (`:702`) and 0.856 (market) / 0.885 (nofeeds+morning) / 0.936 (feeds, no morning) / 0.967 (feeds+morning) (`:717`).
- Extras KILL then KEEP: on 377 days B−C = −41 (t −0.06) was a KILL (`:649-652`). On the 74 fresh days 2026-02-10..04-24, B−C = +7,486/day (t 2.69; ex-top-3 +3,950, t 2.16; top 2 days ≈ 226k of 554k) and the KILL was superseded by a KEEP (`:708-712`). Pooled 451 days: +1,194 (t 1.61). The old-window result is exactly reproducible. Interpretation in the entry: regime heterogeneity.
- Corroboration with published PnL on the 74 days: actual 5,773/day vs replay A 5,478 vs C −2,008; correlation with actual 0.95 for A, 0.73 for C (`:711`).

Panel-sensitive vs not (`:721-722`): `direct-ridge-shape-*` panel-sensitive (full V2RS branch reached the book on 7/210 days; HOLD; rerun blocked because the wrapper `direct_shape.py` is not in the repo). Not panel-sensitive: `da-ref-live`/`da-ref-coef`, `wrong-side-fix-online-refit` (own pipeline), `wind-ramp-timing` (archive re-clear), `wind-native-timing`/`wind-revision-*`, `size-k` (re-clear). Standing caution `:723`: new A/Bs should run on `thermal_live_full` from one bundle with equal `code_sha256`.

Related caveats on the panel itself:
- Faithfulness of `thermal_live_full` (`:729`, `:731-732`): 144/4,394 opposite-side hours (3.3%); fill agreement 86%, by month 2025-01 0.40, 02 0.59, 03 0.81, 04–07 0.82–0.94, 08–2026-01 0.91–0.94. The panel is "side-faithful, not limit-faithful": use it for Ŝ changes. Limit-only changes (H13, OFF/FRAC) need the curve re-clear. Same entry notes `KILL thermal-nuc-live-feeds` was gated on this panel, yet `THERMAL_MERIT = True` is still live.
- Harness bug (`FINDINGS.md:621`, `sf_harness/problems/market_eval.py:182`, `live_market.py:92`): the filter `published["seen"] <= first_seen_utc` excluded D−1's release on 162/165 live days, forcing the v2 fallback on 162/165 days. `seasonal_k=2` and `no_lag1` therefore differed from base on only 3/165 days and "cannot be evaluated on market_full until fixed". It is unclear from the grep whether it was fixed; the later entries (`:562-572`) still say `market_full` lacks the same-poll morning.

## 3. Data available for evaluation

History (zero-team): `data/history/bf318d54…/` (manifest: 2023-01-01 … 2024-12-31, `visibility_cutoff 2024-12-31T12:00Z`, 17,544 hourly rows, `market_tz` UTC; `research/lag1_audit/audit_output.txt`). 462 "history curves" files are NOT in that dir: that dir holds `day_ahead_curves`, `prices_hourly`, `forecasts`, `outlook_*`, `thermal_notices`, `commodity_quotes`, `prices_15m`, `base_truth_15m`. The clearing rule reproduces all 17,544 historical hours exactly (`bot/impact.py:13-14`). `_v2_backtest --start` default 2023-07-01 (so ~550 days; the "550-day history").

Live captured (counted by me with `ls`):
- `research/live_impact/cache/`: 1,367 files; days with `curves_*`: 462; `flow_*`: 462; `exec_*` (our own orders/fills): 282; `data_*` (round data): 159. Date range of files: 2025-01-01 .. 2026-04-07.
- `data/live_forecasts/`: 482 day files, 2025-01-01 .. 2026-04-23.
- Live market index (`FINDINGS.md:652`, `:680`): 451 live days with prices to 2026-04-24; feeds in `_thermal_live_feeds.py` end 2026-02-09 and were extended to 2026-04-24 (`:680-684`). Hence the "74 new days" are 2026-02-10..2026-04-24.
- Older scripts caches: `research/scripts/live_impact/cache` 226 files to 2025-05-15; `cache_feeds` 264 files to 2025-05-12.
- Phases (`research/live_impact/README.md:7-8`): 20 MW phase, then 60 MW from ~2025-07-31 (`FINDINGS.md:~203`, "60 MW phase 2025-07-31"). 180 MW phase: no day with 180 MW captured in the sources I read; it is the last ~4 hours of each game day, per `CLAUDE.md` ("~75–80% of remaining score comes from 180 MW (04:00–08:00 CET)"). Evidence for 180 MW is therefore history re-clear or extrapolation (`research/impact180`, `research/cand180`, `research/sf180_*`), apart from the 60 MW live curves.
- Live K estimation sample (`research/live_impact/RESULTS.md`): 282 days, 6,768 hours (to 2025-10-09); phase20 211 d, phase60 71 d.
- Live full-curve sample that the 60 MW re-clear work uses: e.g. sf_r6_pv "253 days, 4,484 hours, 07-31..04-25" (`research/sf_r6_pv/README.md:~74`). `sf_crowd_fade`: 345 curve days with decoded team net, blocks A 07-31..10-31 (93 d), B 11-01..01-27 (88 d), F 01-28..04-28 (91 d).
- Seasons: history covers 2 full years (every season twice, no teams). Live covers 2025-01 … 2026-04 (~16 months); only one winter 2025/26 plus Jan–Apr 2025 at 20 MW. The "game" runs ~30 s per day-round (`research/sf_crowd_fade/README.md`), so the live sim days are replayed past dates (2025–2026 sim time), not wall-clock days.

## 4. Statistical practice

Harness gate (`sf_harness/stats.py`):
- Paired daily gain = cand − base per period (`:137-139`). Period = one day in `market_*` problems.
- t-stat = Diebold-Mariano with Newey-West/Bartlett long-run variance, bandwidth `floor(4(n/100)^(2/9))` (`:22-41`), HLN small-sample adjustment (`:44-60`). For n=377 the lag is 5. One stat everywhere (`:147`).
- Required t = one-sided Student-t quantile at α=0.05 with Bonferroni over `n_trials` (`:63-65`). On dev `n_trials=1` (`evaluator.py:454`), so the threshold is 1.65. On select, n_trials = select queries spent.
- Second check: moving-block bootstrap p5 > 0, block `min(7, max(2, ceil(n^(1/3))))` (`:68-93`). Binding checks are only these two (`core.py:169`). Trimmed Δ and risk-adjusted score are informational by default (`core.py:167-169`).
- `mde=(z_req+0.84)·SE` (`:148`), `shrink_delta = Δ − sqrt(2 ln n_tried)·SE` (`:149`). Verdict tags: IDENTICAL / WORSE / NOISE / LIKELY WINNER'S CURSE (`:202-214`). Dev `n_tried` counts distinct configs per problem (`evaluator.py:444`).
- The harness does not compute "ex-top-5". Ex-top-5 is done ad hoc in research READMEs and FINDINGS ("drop-top-5" template in `FINDINGS.md:15`).

Rules in `CLAUDE.md` "Evaluation gate": live t ≥ 2.5 paired daily Δ re-cleared with `clear_with_order`; history Δ not negative; wins at all three K (0.0087, 0.02, 0.028); survives dropping top-5 days; months positive/negative counted; pre-register. "History is a sign check only. ~80 variants were already tuned on it (Bonferroni req t ≈ 3.24, `research/decide_drift/part2_out.txt`)." The file shows `part2_out.txt:236-240`: N=65 drift/lag-1 variants → Bonferroni req t 3.18, `sqrt(2 ln N)` 2.89, E[max Z] 2.35.

Pass tiers (defined in each README, e.g. `research/sf_r6_pv/README.md:23`):
- Tier A: t_hist ≥ 2 AND live not worse AND ex-top-5 > 0.
- Tier B: same sign hist and live, z = (t_hist + t_live)/√2 ≥ 2, no half with t < −1, ex-top-5 reported. User memory says Tier B is for small tweaks. Tier L (live-only): full-window paired Δ t ≥ 2 at all three K, Δ>0 on both halves, ex-top-5>0, |corr(o, decoded crowd net)|<0.3 (`sf_r6_pv/README.md:21-22`; `sf_uncrowded/README.md:96`).
- I did not find a single canonical tiers definition in `research/pitfalls.md` (39 lines, ops and backtest pitfalls only, `:5-13`, `:19-24`). The tiers are re-stated per README. There may be one in note-mcp (unreachable).
- Note on Tier B arithmetic: z=(t_hist+t_live)/√2 sums two t-values; the history leg is often a proxy (E5), not an engine run (`sf_search_level/README.md:27`: engine t 0.28 vs proxy t 0.60 for ev3). With both history and live t from windows that overlap in method but not data, the combined z is nominal.

How t is computed in research scripts (examples, not exhaustive): `sf_r2_tl`, `sf_r6_*` and `sf_crowd_fade` use paired daily Δ with a plain t on daily Δ. "ex5" = sum or mean excluding the five best days (`sf_crowd_fade/README.md` table shows "(t, ex-top-5 sum)"). I did not verify whether each script uses NW or an iid t. The `FINDINGS.md:650` entries from harness use NW. `research/wsf_oos_latest` etc. quote "t −1.68" without saying which.

Multiple testing exposure (grep, approximate):
- `FINDINGS.md` decision headers: 26 KILL, 28 HOLD, 5 KEEP, 1 PROMOTE, 1 DEPLOY, 1 HOLD→KILL, 59 HYPOTHESIS headers (two files of the same slug appear twice because the file is union-merged and some entries are duplicated, e.g. `:303/:272`, `:375/:382`, `:724/:737`).
- Research: 128 dirs under `research/`, 78 with README.md, 56 README files containing "verdict". Of verdict lines I counted: 11 "FAIL, no change…", 4 "no candidate…", others single. This is a rough count.
- Strategy variants in `bot/`: about 50 `strategy_*.py` files (v2a_*, v2rs_*, etc.).
- Within-study counts are given by authors: sf_conf_size "about 15 variants tested in this study, so z 2.18 is weak" (`sf_conf_size/README.md:85`); drift/lag-1 family N=65 (above).
- No global multiplicity correction across research directories is applied. Each study uses its own n or only the dev harness's per-problem `n_tried`. The harness dev gate itself uses n_trials=1 (threshold 1.65).

Placebo tests: present in `research/crowd_mech/REPORT.md` (archive without teams, simulated lag-1 cluster, slope +0.0044 ± 0.0021 vs live −0.035), `research/sf_r6_th/README.md:23` (+14 d placebo beats the real effect, +77/d vs −5/d), `research/impact180`, `research/solar_live_eval`. Not a standard step in the harness. The wind-ramp case reported "candidate and diagnostic runs identical" as a control (`FINDINGS.md:581`).

Pre-registration: practiced (HYPOTHESIS entries with explicit rules, e.g. `FINDINGS.md:587`, `:684`), but the rule is sometimes revised after a result (the extras decision changed from KILL to KEEP because a new pre-registered window was added, `:708`).

## 5. Leakage and causality

- Gate time: `bot/backtest.py:88-91` `known_spreads` keeps only hourly products whose `end_utc <= gate` (gate = 12:00 UTC on D−1). `live_market.py` additionally requires `seen <= brief.first_seen_utc` (`FINDINGS.md:309-313`, audit entry: "no leak of unsettled hours"). That same filter is the source of the harness bug in §2, which removes D−1's release in the replay although it was available live.
- Live warm-up mismatch: online-refit `_OBS` is in memory, so live is identical to `active` until 720 matched hours; harness replay warm-up covers all prior days, so the first ~30 replay days are more favourable than live (`FINDINGS.md:316-318`).
- Causality probe (`evaluator.py:133-215`) detects target/feature leakage by perturbing future rows. It cannot detect a mismatch between replay-time and live-time feed availability.
- Vintage: pulled latest pre-gate forecast run equals the gate-time outlook captured in each brief on all 150 audited days (mean abs diff 0.000 MW; `FINDINGS.md:711`, `research/thermal_live_attrib/vintage_audit.py`). Leads 9 and 17 cannot be verified. Backfill of gate feeds verified identical to live-captured on 2025-01-24..26 (`:642`).
- Feed latency vs 6 s cap: `bot/run.py:38` `FEEDS_MAX_S = 6.0`; `bot/run.py:206` `feeds_budget = min(FEEDS_MAX_S, left() - SAFETY_S - DECIDE_RESERVE_S)`. Measured (`FINDINGS.md:741-744`): 30 days, pair latency p50 0.28 s, p90 1.09 s, max 2.42 s, 0 errors, 0 over 3 s; from an idle analysis machine. Not measured: contention at the gate minute, the bot host's network, and the live failure rate (bot.jsonl unreachable). Only recorded count: 143 rounds from 2025-01-29, all with feeds (`research/thermal_feeds/README.md`). Effect: if live feeds fail, the live book is the no-extras book; the extras are worth +7.5k/day on the recent window (`:744`) but ~0 on the earlier 377 days.
- lag1: `FINDINGS.md:463` ("no_lag1 `raw_Δ −1,037 (t −1.95)`, 3/15 months, AND lost −55,440 EUR in 6 live days (10-09..10-14)") and `research/lag1*`, `research/lag1_audit/audit_output.txt` (history, am1/pm1/full1 vs m2/m7: NW t 5.9/8.7/8.4 for lag-1 variants all-sample; m2 t 3.0). The lag-1 gate decision was made on partly the same history that sizes it. History t for lag-1 variants is described as in-sample, "~80 variants already tuned on it".
- Refits including the test window: `sf_r6_pv` fits γ walk-forward over days up to D−2 (`:15`). `sf_crowd_fade` fits halves cross-wise (A scored with the B-fit, B with the A-fit; only F is genuinely forward). `sf_harness walk_forward` uses train + test rows strictly before the block with known targets (`robust.py:38-60`).
- Look-ahead in realised: `live_impact` K_real regression uses day fixed effects and DA0 with all identified team orders removed (`research/live_impact/README.md:20-27`). Team-order identification is heuristic, and the README states the cap-bucket flow estimate attenuates K toward 0.
- Frozen-window leakage in selection: `sf_crowd_fade` froze the window at 04-28 because the live log diverged after 04-29 (game runs a round per 30 s). `crowd_table.refresh` once left holes (01-06..01-10, 01-17..02-02) which changed the night-block verdict (`FINDINGS.md:325-328`).

## 6. Impact modelling

- Own DA impact: `bot/impact.py` `PROFILE` from the zero-team 2023–24 history, mean (not median) price-taker adverse impact per UTC hour at volumes 0..3000 MW (`:130-191`); linear fit `K_EUR_PER_MWH_PER_MW = 0.0086` (`:192`). Docstring (`:18-20`, `:134-136`): live impact is a lower bound because other teams add same-side flow.
- Own realised impact: `REALISED_K_IMBALANCE = 0.0195` is "inferred, not measured" from an imbalance regression (`bot/impact.py:193-195`, `research/discovery.md`). Total K ≈ 0.028 (`research/pitfalls.md:28-29`).
- Live measurement (`research/live_impact/RESULTS.md`, pre-registered rule C "no change", "insufficient power"): K_DA live/hist ratio R = 0.91 ± 0.02 (all), 1.02 ± 0.05 (phase60); K_real (day FE) −0.0149 ± 0.0018 all, −0.0205 ± 0.0021 phase60, +0.0016 ± 0.0030 phase20; K_real CI [−0.0185, −0.0113] vs bot −0.0195; max |re-cleared DA − API DA| = 0.2825 EUR/MWh over 6,768 hours. Own vs others split of K_real at phase60 is noisy ("own" +0.0065 ± 0.0191 vs "others" −0.0224 ± 0.0028).
- Crowd (other teams) K: `research/crowd_mech/REPORT.md` slope of spread on team flow −0.035..−0.046 EUR/MWh/MW (bare −0.0455 ± 0.0054); implied K_real ≈ 0.028 (90% CI 0.023–0.040); "every team at full sell at 20 MW lifts the spread +0.62 ± 0.15 EUR/MWh". `FINDINGS.md:~203`: team net DA flow moves the spread by −K per MW, K ≈ 0.028; corr(S-hat, others' net flow) 0.69–0.81 in every hour; others' flow per EUR of S-hat grew from ~6 MW (20 MW cap) to ~20 MW (60 MW cap).
- Use in sizing: `bot/impact.optimal_volume` maximises v·(edge − impact(others+v) − realised_k·x) (`:212-247`); `limit_price` uses frac 0.25 (`:250-256`). The AGENTS gate requires wins at K ∈ {0.0087, 0.02, 0.028}.
- Does the re-clear account for others' reactions? No, as far as the code shows. `bot/_v2_backtest.clear_book` (`:28-62`) and `impact.clear_with_order` add only our orders to a fixed curve; E3 subtracts our logged orders from the released curve (`sf_r6_pv/README.md:19`) and adds the candidate's. Other teams' orders are frozen at what they submitted in the actual live round. Teams that trade our signal (corr 0.69–0.81 with Ŝ, `FINDINGS.md:~203`) would not change their orders in the replay if our book changed. The realised price is also taken as recorded, adjusted only linearly by K·Δnet (`sf_r6_pv/README.md:19`). The Eval writeups state this as "crowd" caveats, e.g. `research/sf_uncrowded/README.md:96` ("history cannot test it … Tier L (live-only) … not proposable on current evidence") and `FINDINGS.md:380` (fails Tier A/B "no crowd in history").
- E4 observed-price replay has no impact at all: `FINDINGS.md:582` states a 0.6 EUR/MWh limit shift "turns into a different fill only when the clearing price falls in that gap, so the live arm has almost no power"; the same overlay measured −45.60 EUR/day (t −0.90) in the archive re-clear.

## 7. Evidence of evaluation mismatches (replay/proxy vs live)

1. Proxy vs re-clear (`research/sf_r2_tl/README.md:82`): "ev3 is +90k on the proxy and +16k on the re-clear. The re-clear is the number to trust at 60 MW." `research/sf_search_level/README.md:27`: ev3 proxy t 0.60 vs engine t 0.28.
2. Night block, 60 MW (`FINDINGS.md:198-254`, `:325-342`, `:377-380`, `:575-577`; `research/sf180_search`):
   - 00:10Z: switched off live after a proxy over 123 days (07-31..12-18): off 00–05 = +2,501/day vs full 93/day, paired t 2.50, ex-top-5 +2,804, win days 63%. Basis: July–November.
   - 00:21Z: reverted. Live 12-15..01-05 (22 days): the block had Ŝ hit rate 0.58, others made +2,536/day, we made −699; estimated cost of the filter about 70k. Entry itself says "the rule went live without a holdout from another season".
   - 00:40Z: with complete data to 02-10, the night block proxy again negative: −406k over 187 days, t −2.36, 62% losing nights; by month Aug −105, Sep −65, Oct −112, Nov −48, Dec +61, Jan +5, Feb 1–10 −121 (k EUR). After the revert, actual night PnL 01-09..02-10 (n 34) = −71k.
   - 00:50Z: night-off redeployed ("lead's decision"), yet "fails Tier A and Tier B formally (550-day history t −4.1 against a night cut, no crowd in history; the block earned money at 20 MW)". Commit `6603dbe` ("revert(bot): restore the full book, drop the night-hours filter") and commit `4224e35` (180 MW book: keep 00–05 off, plain off beats night20, HOLD) show the back-and-forth. Later: data to 2026-04-06, night block 00–05 alone −179k over 250 days (t −1.15), split 07-31..11-30 −157k (t −1.57), 12-01..04-06 −22k (t −0.18); correlation of daily night-mean spread with its lag 2–3 d ≈ 0 (`:575-577`).
   - Data gap that changed a verdict: the `crowd_table.refresh` hole (`:325-328`), where the 00:21 entry extrapolated from an incomplete window (+67k by 12-27 vs +28k in the final window).
3. `v2a_pure_fast` / online refit (`FINDINGS.md:159`, `:309-319`, `:426-438`, `:556-558`): Aug+Sep 2025: +613,595 EUR (+261,512 + +352,084) at 60 MW, replay on a 60-day slice, best of 9 variants, "no paired t reported" (`:318`); 01:40 CET audit: "causal OK, deployable". 02:00 CET retraction: March 2025 replay pure_fast −25k (t −0.09) and Mar–Apr +27k (t +0.08), ex-top-5 −347k; hit rate 0.527/0.545 vs 0.567. Final: new window 2025-11-22..2026-04-06 (136 d): pure_fast −754k (t −1.68), all arms < active (`:557`); Aug–Sep reproduction matched `00daf84` (+606k, t 2.56). Conclusion in the log: "the Aug–Sep gain was selection on one regime". Hit rate out-of-sample 0.51–0.53 vs active 0.547.
4. Extras (`:649-652` vs `:708-714`): KILL on 377 days (−41, t −0.06), then +7,486/day on 74 new days (t 2.69), superseded. Gains concentrated: top 2 days ≈ 226k of 554k.
5. `no_lag1` (`:463`): harness raw Δ −1,037 (t −1.95), 3/15 months, and live loss −55,440 EUR in 6 days (10-09..10-14) when `LAG1_ENABLED=False`. In the same entry block, the harness bug (`:621`) made 162/165 days fallback so several flag tests could not be evaluated.
6. October VM writer (`:612`, `:554`, `:600-611`): reconstructed October books miss both accepted revisions; replay was side-faithful except October 2025 (10.1% agreement), which matches the VM-only October writer.
7. Live vs hist sign disagreements recur: `research/sf_leaders_q1/README.md:6` (all leader-style factors have opposite sign in 550-day history vs live 2025), `sf_r6_pv/README.md:73` (history −0.65/−1.87, live positive), `sf_r6_th/README.md:23` (live −5/d t −0.11 vs history +164/d t +1.83), `sf_factor_atlas`, `sf_r2_fc/README.md:45` (signs of revision features flip history vs live; corr(s,Ŝ) 0.14 live vs 0.29 history), `solar` (hist t 1.04 vs live t −1.72, `CLAUDE.md` gate text).
8. 60 MW reality vs a model that gated decisions (`research/audit60/REPORT.md:1-30`): predicted per MW/day 243 (rival_proxy hist @60 × 0.95), actual 53–55 (14th of 21); my minus top-3 −100.5 ± 83.4; P(1st) recomputed ≈ 0.00 vs earlier ≈ 0.95; all six self-checks passed but "test nothing from the 60 MW phase" (`:1` table).
9. Mixed signs in the crowd work: `crowd-adapt` entries (`FINDINGS.md:453-466`, `:614-621`) killed variants on Round 2; one found a harness fallback bug; `sf_crowd_fade` proxy c1 +4335 / +2839 on the cross-fit halves, then −3821 (t −1.05) on fresh F.
10. Sample note: `sf_crowd_fade/README.md` says the A/B halves are scored with the opposite half's fit (A with B-fit, B with A-fit); only F is forward-chained.

## Collector notes (my views, not facts)

- The deepest structural mismatch: the 60/180 MW question is answered by E3 (static-crowd re-clear), E4 (no impact), or E5 (proxy). None models how the other ~20 teams respond to a different book. The repo's own evidence says the crowd trades our signal (corr 0.69–0.81) and its response grew with the cap (6→20 MW per EUR of Ŝ).
- "Fresh live data" is one sim year. Windows that look independent (Aug–Sep, Nov–Apr, the 74 new days) are consecutive regimes of one game, with each regime change (Jul, Dec, Feb–Apr) reversing earlier conclusions: online refit, night block, extras. A single 74-day window carried by ~2 days (226k of 554k) turned a KILL into a KEEP.
- The reversals suggest the real out-of-sample unit is "regime", not "day". Day-level NW t overstates evidence when the sign flips across regimes.
- Multiple testing: the dev gate uses `n_trials=1` (threshold 1.65), while ~26 KILL, 28 HOLD and ~50 strategy files exist. The CLAUDE.md gate at 2.5 partly compensates, but tier B (z ≥ 2 on combined t's) is looser than the Bonferroni value the repo itself computed (3.18 at N=65).
- The history leg of tiers is often a proxy (E5) that the repo itself calls optimistic (ev3 proxy t 0.60 vs engine 0.28; full-fill assumption). History also has no crowd, so "history Δ not negative" tests a different game.
- E4 fills on recorded prices have almost no power for limit-level changes (wind-ramp case) and cannot detect self-impact; E4 results were also contaminated by (a) no-extras fallback, (b) the `seen <= first_seen` bug, (c) code-drift between arms. Reported KILLs from that panel are weaker than their wording.
- Decisions that moved the live book were made on proxies and short windows, then reversed (night off → on → off; `v2a` "deployable" → KILL). The log records the corrections honestly, but the pattern is the evaluation risk.
- The 180 MW phase carries ~75–80% of score yet has no captured 180 MW live day in the sources I read. All 180 evidence is extrapolated from 60 MW curves and zero-team history.
- Feed-fetch failure rate live is unmeasured (bot.jsonl unreachable). Because extras are worth +7.5k/day in the latest window, a replay with extras on may overstate live if the bot falls back to no-extras on some rounds.
- Items I did not check: whether `market_eval.py:182` was fixed; per-script t-stat definitions in most research READMEs; whether any FINDINGS tier definition lives only in note-mcp.
