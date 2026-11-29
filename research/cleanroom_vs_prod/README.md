# Clean-room model vs production v2rs, piece by piece

Status: PRE-REGISTRATION written before any comparison number was computed. Results are appended below under "Results".

Analysis research, not a gated harness run (AGENTS.md rule 2): no number here is a gate claim. The production replay
ran on the VM from a temp copy of the local `bot/`; nothing local was evaluated, VM checkout untouched.

## Production snapshot
- HEAD `5226020b9afa2539131dd78c356b1926eb48cc1` (master) plus uncommitted local edits in `bot/` (`git diff --stat bot/`):
```
     bot/index_market.py  |  5 ++++-
     bot/strategy_v2.py   | 15 ++++++++++++++-
     bot/strategy_v2r.py  |  2 +-
     bot/strategy_v2rd.py | 35 +++++++++++++++++++++++++++++++----
     bot/strategy_v2rs.py |  7 +++++++
     5 files changed, 57 insertions(+), 7 deletions(-)
```
  The local edits only add a `ladder_delivery` context var / limit-shift plumbing (HOUR_DAYS=0 default) and an env-gated
  Saturday option (default off); they do not touch features, ridge fits, DA view, drift shift or sizing. Predictions are unaffected.
- Production = `bot/strategy_v2rs.py` -> `strategy_v2rb` -> `strategy_v2` -> `_v2_core`, `features.py`. Ridge LAM 50, K_REAL 0.0195,
  drift shift K 0.5 (HL 10 d, cap 15, min 5 d), SOLAR geometry off, wind/thermal overlays off (decide called without flags).

## Pre-registration
Comparison days: clean-room OOS test days 2025-10-01..2026-08-27 (331 days x 24 h = 7,944 h), identical hours for both models.
Production predictions are made as at each day's gate (D-1 12:00 UTC): `core.fitted(min(gate, t_end), extras, 50)` on the
archive in `data/history`, trailing R2 spreads/DA from the official R2 tape for products ended by the gate, drift-shift
and D-hat bias stores updated chronologically from 2025-07-31 (cold start, as the harness `round2_official` replay).
Primary production run uses the forecasts/notices feed extras (as live `bot/run.py` does); the no-extras variant is a sensitivity.

Metrics (each model vs realised, same hours):
1. Solar, wind, demand: forecast of the realised level (own blend + own predicted surprise): MAE, RMSE (MW), MAE as % of
   installed capacity (solar, wind; mean installed over test) or % of mean demand; correlation of predicted vs realised
   surprise (own blend), and the same two quantities for surprise vs a COMMON reference (equal-weight mean of the four providers'
   latest outlook run). Paired test on daily-mean absolute error (and squared error).
2. Thermal availability (realised minus announced): MAE, RMSE, correlation of predicted vs realised shortfall. Production: e_thermal.
   Clean room: nuclear model (zN basis) and total-thermal (fossil + nuclear) prediction.
3. DA price: MAE, RMSE, MAE % of mean |DA|; paired on daily MAE and daily MSE. Production D-hat = raw `d_hat` (no bias b); also D-hat + b.
   Clean room: market_da `oos_predictions.parquet` variant STRUCT.
4. Spread: MSE vs forecast 0 (skill %), correlation, sign hit rate (hours with nonzero forecast), frictionless PnL at 60 MW fixed
   sign, frictionless PnL under each model's own sizing rule (prod: q=min(60,|S|/(2*0.0195)); clean room: q=min(60,|S|/(2*0.00616))
   with frictionless meaning PnL = q*sign*spread, no impact), prod S-hat (before/after drift) vs clean-room spread_a head-to-head, 50/50 blend.
5. Self-impact: production K_REAL 0.0195 vs clean-room estimates (execution k 0.00616 on DA; settlement self-impact 0.066/0.085/0.179 per MW,
   final from market_settlement/self_impact.json). Net PnL of production's sizing on the same S-hat at q_K = min(cap,|S|/(2K_size)) with K_size in
   {0.0195, 0.066, 0.085} and true cost K_true in {0.0195, 0.066, 0.085}: PnL = sum q*(sign*spread - K_true*q), 60 and 180 MW. Crowding caveat noted.
6. Context: team's realised R2 PnL (official receipts) on the same days; sign agreement of the reconstructed v2rs book with the receipts' net position.

Paired test (all comparisons): per-day aggregated loss differences (mean over 24 h), Newey-West t with 7 lags (HAC mean of
the difference), months better/worse (by month mean of difference), mean difference with the 5 best (largest favouring-clean-room) days removed.
Winner rule: |t| >= 2 picks the model with the smaller loss (larger PnL); otherwise "tie". No tuning on test days. Delta % =
(clean-room - prod)/prod of the headline metric (loss: negative = clean room better).
Decision rule for swap candidates: a piece is a swap candidate if clean room wins with |t|>=2 and the months split is not worse
than 8/11, and a blend candidate if tie with correlation between the two predictions < 0.9 and 50/50 blend beats both at |t|>=2.

---

# Results

All numbers: `out/summary_table.csv`, `out/detail_metrics.csv`, `out/extra.json`, `out/spread_*.csv`, `out/self_impact_*.csv` (produced by `analyze.py`
from the saved production replay `out/prod_extras1.parquet` and the clean-room OOS files). 331 days, 7,944 identical hours. Paired = daily-aggregated
loss/PnL difference, Newey-West t (7 lags). Delta % = (clean room - prod)/prod of the headline metric (for the spread skill row it is a difference in
percentage points). Sign convention of t: for loss rows negative = clean room better, for PnL rows positive = clean room better; winner column applies the
|t| >= 2 rule. Surprise-correlation rows are paired on the daily mean of (predicted surprise x realised surprise) vs the common reference.
Spread "corr" and "sign hit" rows reuse the squared-loss / sign-hit paired test as marked in the CSV.

## Production reconstruction and faithfulness
- Replay: `prod_replay.py` (run on the VM from `/tmp/cr-vs-prod-2146315257`, a copy of local `bot/`; the VM checkout was not touched). It calls
  `strategy_v2rs.decide` day by day for all 393 R2 days (cold start 2025-07-31), exactly the harness `BotOrders` patching (no dhat/live files,
  empty seed), with the settled R2 tape up to each gate as `spreads` and the official brief outlook. Primary run adds `_forecasts`/`_notices` from
  `grid-r2-feeds-20260828` (the extras live `bot/run.py` passes); `extras=0` is the sensitivity (what the harness `round2_official` replay sees).
- Environment deviation: the canonical VM venv `/srv/hackathon/apps/second-foundation-quant/.venv` is not readable by my user (numpy `.so` is
  `rwxr-x--x metju`, no read for others), so the script ran with the interpreter of `/srv/hackathon/apps/padi-lab/.venv` (numpy 2.5.5, pandas 3.1.1; bot code
  needs only numpy/pandas). `OMP_NUM_THREADS=1`. I did not change any permission.
- Structure facts that matter: production's imbalance ridges (e_solar/e_wind/e_load/e_thermal), c coefficients, final ridge and D-hat ridge are fitted
  ONCE on the zero-team 2023-24 archive (`cutoff = min(gate, archive end)`), never refit on R2. R2 enters only through trailing spreads/DA features, the
  drift shift (K 0.5, half-life 10 d) and the D-hat bias. 2025-07-31 fell back to a plain strategy (no residual history), outside the test window.
- Book faithfulness: reconstructed v2rs net MW vs the team's actual R2 net position, hours where both are nonzero (5,998 test hours; the team traded 75.5% of
  test hours): **sign agreement 96.2% (test window), 96.0% over all 393 days**; 95.1% in Aug-Sep 2025, monthly 89%-100% (lowest Oct 2025 89.1%, Jul 2026 92.4%,
  Nov 2025 94.0%, Jun 2026 94.7%, Aug 2026 94.2%; 99-100% Dec-Mar); only one day below 50% (2026-04-15). Production changed during R2 and in the live game the
  team ran other selectors, so the Oct-2025 and Jun-Aug-2026 dips are where I expect the live book to differ from v2rs, but I did not diagnose them.
- Internal consistency: the frictionless PnL of the reconstructed book (net MW x spread) = 4,567 EUR/day equals the own-sizing 60 MW rule on S-hat (4,567), as it should.

## Summary table (primary production run = with forecasts/notices extras)
| piece | prod metric | clean-room metric | Δ (%) | paired t | months CR better/worse | winner |
|---|---|---|---|---|---|---|
| Solar level MAE (MW; % of installed) | 927 (4.56%) | 849 (4.18%) | -8.4 | -6.48 | 11/0 | clean room |
| Solar surprise corr vs common ref (equal-weight blend) | 0.287 | 0.328 | +14.4 | +3.56 | 9/2 | clean room |
| Wind level MAE (MW; % of installed) | 1733 (10.04%) | 1738 (10.06%) | +0.2 | +0.36 | 7/4 | tie |
| Wind surprise corr vs common ref (equal-weight blend) | 0.180 | 0.133 | -25.9 | -0.96 | 4/7 | tie |
| Demand level MAE (MW; % of mean demand) | 793 (4.36%) | 752 (4.14%) | -5.2 | -4.22 | 11/0 | clean room |
| Demand surprise corr vs common ref (equal-weight blend) | 0.238 | 0.362 | +52.2 | +5.16 | 10/1 | clean room |
| Thermal shortfall MAE (MW; realised-announced), clean room = nuclear+fossil total | 613 | 638 | +3.9 | +2.61 | 2/9 | production |
| Thermal shortfall corr(pred, realised) | 0.495 | 0.429 | -13.2 | +2.26 | 1/10 | production |
| DA price MAE (EUR/MWh; % of mean |DA|) | 21.59 (32.4%) | 3.44 (5.2%) | -84.1 | -26.85 | 11/0 | clean room |
| DA price RMSE (EUR/MWh) | 27.26 | 6.87 | -74.8 | -15.35 | 11/0 | clean room |
| Spread forecast MSE skill vs 0 (%) | -6.51 | -0.24 | +6.3 | -3.81 | 10/1 | clean room |
| Spread corr(pred, realised) | 0.085 | 0.148 | +74.6 | -3.81 | 10/1 | clean room |
| Spread sign hit rate | 0.521 | 0.547 | +5.0 | +2.63 | 10/1 | clean room |
| Frictionless PnL, 60 MW sign (EUR/day) | 4537 | 7660 | +68.8 | +1.74 | 8/3 | tie |
| Frictionless PnL, own sizing, 60 MW cap (EUR/day) | 4567 | 7790 | +70.6 | +1.79 | 8/3 | tie |
| Frictionless PnL, 180 MW sign (EUR/day) | 13610 | 22979 | +68.8 | +1.74 | 8/3 | tie |
| 50/50 blend vs prod S: frictionless 60 MW sign PnL (EUR/day) | 4537 | 6533 | +44.0 | +1.88 | 7/4 | tie |
| [struct-only] Prod s_struct vs cr spread_a: MSE skill vs 0 (%) | -0.32 | -0.24 | +0.1 | -0.06 | 6/5 | tie |
| [struct-only] Frictionless PnL, 60 MW sign (EUR/day) | 8884 | 7660 | -13.8 | -0.71 | 4/7 | tie |
| [struct-only] 50/50 blend (prod s_struct + cr_a) vs prod s_struct, 60 MW sign PnL | 8884 | 8995 | +1.2 | +0.10 | 6/5 | tie |
| [internal] prod s_struct vs prod final S-hat (after ridge+drift), 60 MW sign PnL | 4537 | 8884 | +95.8 | +2.99 | 9/2 | n/a (prod struct-only vs prod final; 'clean room' col = s_struct) |

Rows prefixed `[struct-only]` compare the clean room with production's structural spread s_struct = c0 + sum c ê (before the final ridge and drift), because
the final production S-hat is worse than its own structural part (see spread). `[internal]` is a production-vs-production check, not a comparison.

## Per-piece findings and why
**Solar (clean room wins on MAE and on surprise skill).** MAE 849 vs 927 MW (4.18% vs 4.56% of installed; 11/0 months, t -6.5). The squared-error gain is
small (t -1.5): the benefit is in typical hours, not tails. Surprise correlation vs the common equal-weight reference 0.328 vs 0.287 (t 3.6). Information difference:
the clean room corrects the provider mean with two realised/physical terms, `cf = m (0.842 + 0.219 eB + 0.780 dcf)` (eB = realised bias of D-1 hours 00-11, known at the
gate; dcf = daily mean provider cf, a contrast stretch) and refits monthly on R2. Production's e_solar is a linear ridge on provider-minus-DA gaps, DA cf, hour dummies and
the last-run revision, fitted once on 2023-24 history, with no realised-D-1 information. Production's revision feature matters: without the feed extras its own MAE
is 954 and surprise corr 0.19.

**Wind (tie).** MAE 1,738 vs 1,733 MW (10.06% vs 10.04% of installed, t 0.36). Own-blend surprise corr is actually higher for production (0.296 vs 0.244); vs the
common reference 0.180 vs 0.133 (t -0.96, tie). Both beat their own blends by about 3-7% MAE; wind error is mostly provider-common noise. No swap case.

**Demand (clean room wins).** MAE 752 vs 793 MW (4.14% vs 4.36% of mean demand; 11/0 months, t -4.2; squared-error t -3.7), surprise corr 0.362 vs 0.238 (t 5.2).
The clean room model is `mean(4 load providers) + a_hour + 2 seasonal harmonics`, i.e. a systematic hour-by-season bias that production's ridge (hour dummies + gaps, fitted on
2023-24 only, no seasonal term) cannot represent. Production's DA load view is also the equal-weight mean (identical to the equal reference here), whereas the clean-room
curve analysis finds the auction uses weights 0.25/0.25/0.27/0.24, so the two blends are nearly the same and the gain is the bias term. Inference from the code/reports, not an ablation I ran.

**Thermal availability (production wins).** MAE 613 vs 638 MW (clean-room total = nuclear + fossil model), corr 0.495 vs 0.429; production better in 9 of 11 months, paired
abs-loss t +2.6 (squared t +2.3); nuclear-only clean room is much worse (MAE 848, t +15). Production's thermal target is the whole thermal shortfall and its feature
`returning_outage_mw` (outages announced to end by the hour, from the notice feed; corr -0.49 with shortfall) is what carries it; the clean-room fossil model is flagged not final in its integrated report.

**DA price (clean room wins by a wide margin).** MAE 3.44 vs 21.59 EUR/MWh (5.2% vs 32.4% of mean |DA| 66.6), RMSE 6.87 vs 27.26, 11/0 months, t -26.9 (production
D-hat + its bias term: MAE 18.78, still t -19.4). Production's D-hat is a ridge on v1 features fitted to 2023-24 zero-team prices (bias +8.4 EUR/MWh on R2); the clean room rebuilds
supply and demand curves from fundamentals, fuel quotes and announced outages and clears them with the exact auction rule. Relevance: production uses D-hat only to place limits, never for
side or size, and v2rs puts half the volume 10-20 EUR aggressive, so the PnL value of a better D-hat is limited to fills/limits, not measured here.

**Spread forecast.** Neither has squared-loss skill vs 0; production is negative: MSE skill -6.5% (t -3.0 vs zero, 4/7 months) vs clean room -0.24%; corr 0.085 vs 0.148; sign
hit 52.1% vs 54.7% (t 2.6). Clean room wins MSE (t -3.8, 10/1 months). Frictionless 60 MW sign PnL 4,537 vs 7,660 EUR/day (t 1.74, 8/3 months; ex-best-5 gain 1,086, t 0.6): tie by the
|t| >= 2 rule, same at 180 MW (13.6k vs 23.0k EUR/day, same t because sign-only scales linearly) and with own sizing (4.6k vs 7.8k at 60, t 1.8; at 180 own sizing 13.4k vs 23.8k, t 2.0).
50/50 blend of final S-hat and spread_a: 6,533 EUR/day (vs prod +1,997, t 1.88; vs clean room -1,126, t -1.09; MSE blend vs prod t -6.2 (11/0), vs cr +41 t 1.5): helps production, does not beat the clean room alone.
Why: production's structural part is as good as the clean room's (s_struct skill -0.32%, corr 0.136, 60 MW sign PnL 8,884 EUR/day; vs cr_a 7,660, t -0.71 tie; MSE t -0.06), but the layers added after it degrade
it: final ridge on trailing-spread features and the drift shift cut frictionless 60 MW PnL from 8,884 to 4,537 EUR/day (struct vs final t +3.0, 9/2 months; shift alone 6,271 -> 4,537, t 1.7).
Production without feed extras: 2,554 EUR/day (corr 0.039). That is the clearest finding: in this replay the best production spread is production's own s_struct, and the swap
that matters is not clean room vs production but which production layer to keep. Caveat: this replay uses 2023-24-only ridge fits, so it may differ from the live-trained team model.

## Self-impact and sizing (`out/self_impact_sizing.csv`, `out/self_impact_paired.csv`)
Production K_REAL = 0.0195 EUR/MWh per MW. Clean room: DA-clearing impact of a market order k = 0.00616 (execution); settlement-side own-position effect, final estimate
`self_impact.json`: 0.085 EUR/MWh per MW sold (95% CI 0.070-0.099), 0.066 with controls for other teams' net sells, naive 0.179; it appears mainly when trading the same side as other teams (saturating
aggregate) and is about 0 once an aggregate team term is in the model, and linear extrapolation beyond 60 MW is an assumption. So 0.0195 sits 3x above the DA-only impact and
3.4-4.4x below the settlement estimates. Net PnL, EUR/day, production S-hat, q = min(cap, |S|/(2 K_size)), cost K_true*q^2 charged on top of sign x spread x q (test window):

| cap | K_size \ K_true | 0.0195 | 0.066 | 0.085 |
|---|---|---|---|---|
| 60 | 0.0195 | 2,990 | -771 | -2,307 |
| 60 | 0.066 | 3,087 | -85 | -1,381 |
| 60 | 0.085 | 3,091 | +149 | -1,053 |
| 180 | 0.0195 | 1,043 | -28,344 | -40,352 |
| 180 | 0.066 | 4,476 | -11,700 | -18,309 |
| 180 | 0.085 | 5,539 | -6,802 | -11,844 |

Sizing at the true K rather than 0.0195 gains at 60 MW +686/day if true K = 0.066 (t 2.6, 10/1 months) and +1,254 if 0.085 (t 3.8); at 180 MW +16.6k (t 9.1) and +28.5k (t 11.9). Production's sizing is
at the 60 MW cap in 90% of hours (72% at the 180 cap) at K 0.0195; at K 0.066 the shares fall to 69% / 24%, and at 0.085 to 61% / 13%; mean q 57 -> 50 -> 48 MW at 60 cap and 155 -> 104 -> 88 MW at 180 cap.
Even with correct K the production S-hat nets about zero or negative at K_true >= 0.066 (60 MW: -85 and -1,053 EUR/day; 180 MW: -11.7k, -11.8k), while the clean-room spread_a at matched K nets +3,238 / +2,274 at 60 MW and +689 / +13 at 180 MW
(`self_impact_sizing.csv`). Crowding caveat: the settlement effect is estimated on team-wide flows; if other teams are on the opposite side the cost is smaller or negative, and if all follow the same signal it is bigger.
My sizing table charges the settlement estimate as a pure quadratic own cost and ignores the DA-clearing component (k 0.006), so it is a bound, not a forecast.

## Context: team's realised R2 PnL (official receipts / final books)
Mean 3,108 EUR/day over the 331 test days (daily NW t 1.61); whole R2 2,851/day per `research/round2_official`. Reconstructed v2rs book at recorded prices, frictionless: 4,567 EUR/day; paired vs the team +1,459/day, t 1.71, 7/4 months, ex-best-5 +434, t 0.52.
Both are well below the 7.7-7.8k/day the clean-room frictionless spread_a rule would earn, and clean-room net PnL needs self-impact below about 0.5 of the scale assumed in its own report.

## Swap candidates (see final report) and caveats
1. Drop or down-weight production's post-structural layers (final ridge + drift shift) toward s_struct; blend s_struct with cr spread_a (blend 8,995 vs 8,884, no gain, t 0.1): a production-internal fix worth a gated run, not a clean-room piece.
2. Clean-room demand and solar surprise models into production's s_struct (replacing ê_load, ê_solar) with c re-fitted; demand t -4.2 / corr +0.12, solar t -6.5. Not tested here (needs a refit of c); gate it.
3. Clean-room market_da as D-hat for limit placement (MAE 3.4 vs 21.6); only the limits depend on it, so PnL gain is untested.
Keep production thermal (returning_outage feature); wind tie. Spread-level conclusions are frictionless and the clean-room walk-forward was designed with its own multiple looks (six candidates plus ablations); the production replay is a reconstruction (96% sign agreement),
trained on history only, so absolute production numbers may differ from what the live team trained.

## Reproduce
```
# 1. copy bot/ to a fresh VM temp dir and replay (VM, 1 thread; interpreter caveat above)
tar czf /tmp/botcopy.tgz bot research/cleanroom_vs_prod/prod_replay.py ; scp to VM ; mkdir /tmp/cr-vs-prod-N ; tar xzf ; ln -s <canonical>/data data
cd /tmp/cr-vs-prod-N; for x in 1 0; do PYTHONPATH=$PWD OMP_NUM_THREADS=1 <python with numpy/pandas/pyarrow> research/cleanroom_vs_prod/prod_replay.py $PWD/data prod_x$x.parquet $x; done   # ~1 min each
# copy prod_x1.parquet -> out/prod_extras1.parquet, prod_x0.parquet -> out/prod_extras0.parquet
# 2. local light analysis (pandas/numpy only)
CR=/home/lufy/hackathons/second-foundation/cleanroom
$CR/.venv/bin/python research/cleanroom_vs_prod/analyze.py $CR $PWD > research/cleanroom_vs_prod/out/analyze_stdout.txt
python3 research/cleanroom_vs_prod/render.py   # out/summary_table.md
```
