# dayside2_size: meta-sizing on days where we are likely wrong on the day direction

Research only. No API calls, nothing under bot/, runs/live (read only), systemd or SF_* touched. Disk data only.
Reuses research/dayside_commit/run.py (live re-clear loop + history proxy), research/dayside_direction (nlr feature,
data/dayside_direction/days.parquet), research/dayside_leaders (leader-free ridge, days_*.parquet),
research/krejzac/dd_who.py (drawdown episodes). Big outputs: data/dayside2_size/.

Origin: dayside_SYNTHESIS.md "Další testy" #1. On 119 live one-sided days where our daily mean is on the wrong side the
base loses -28,995 EUR/d. The idea is to halve exposure on days where a gate-known signal disagrees with our direction.

## PRE-REGISTRATION (written 2026-11-29, before any number in this study was computed)

**Definitions.**
- Trading hours T = 06..23 UTC (night off, as live). `shm_D` = mean over T of the gate Ŝ' that drives the book
  (live: sf_shadow Panel S = Ŝ_v2r + drift + thermal, as in dayside_commit; history: research/overlay/hist_shat.parquet
  `s_hat`, OOS v2). Its sign is our day direction.
- `nlr_D` = 4-provider consensus net-load (load − wind − solar) revision, mean over hours 06–23 of D, gate vintage
  (latest issue ≤ D−1 12:00 per technology×provider) minus early vintage (earliest issue for D, about D−2 19:00), GW.
  Taken unchanged from data/dayside_direction/days.parquet (build.py asserts create_date ≤ gate). Positive nlr means
  more net load than first forecast, i.e. bullish for the realised price, the same sign convention as spread.
- Wrong-direction day: sign(shm_D) ≠ sign(y_D), y_D = mean realised spread over T.

**Rule M1 (primary).** On day D, if nlr_D and shm_D are both finite and non-zero and sign(shm_D) ≠ sign(nlr_D), every
hour's order size is multiplied by 0.5. Sides and limit prices are unchanged. Otherwise the base book is unchanged.
Factor 0.5 is fixed, there is no threshold.

**Rule M2 (secondary).** The task asks for sign(L̂), the walk-forward prediction from research/dayside_leaders, "only if
gate-legal and leader-free". L̂ there is NOT leader-free: on live it is a ridge fitted on the leaders' implied side L,
and on history it is that model frozen on all live days (look-ahead). So sign(L̂) is not used. The leader-free
prediction in the same study is the ridge on y (`yhat` live, `yhat_wf` history, same 18 COMMON gate features, λ = 10).
Its walk-forward trains on days up to the day before each test block, and y of D−1 is not fully settled at D−1 12:00.
I recompute it here with the same features, λ, start (90 usable live days / 120 history days) and 30-day refit, plus a
2-day embargo (training days ≤ first test day − 2; asserted). Call it ŷ_free. M2: scale 0.5 when
|shm_D| < trailing tercile (33rd percentile) of |shm| over the 365 days ending D−2 (min 60 days; history Ŝ through
2024-12 then live Ŝ, one continuous series) AND sign(shm_D) ≠ sign(ŷ_free_D). Days without ŷ_free or the tercile: no
trigger.

**Books / evaluation.**
- Live: re-clear on released DA curves 2025-03-01..2026-07-16 (dayside_commit/cf.py method, cap 60 MW on all days,
  10 orders, our live orders removed). Variants per day: `base` (v2rs ladder incl. H13) and `half` (same tranches,
  MW × 0.5). A rule picks half or base per day. K = 0.0195 headline, 0.0087 / 0.028 reported. Split by era: 20 MW era
  (days < 2025-07-31, the re-clear still uses 60 MW books) and 60 MW era (≥ 2025-07-31).
- History: fixed-price proxy 2023-07-01..2024-12-30 on hist_shat: q = clip(Ŝ/2K_real, ±60), half = 0.5q,
  pnl_h = q·(spread − K·q), K = 0.0195, hours 06–23.
- Paired daily Δ = rule − base (EUR/day) over all days (untriggered days have Δ = 0): mean, t, ex-top-5-days mean,
  months +/−, halves t. Also: fraction of days triggered, P(wrong | triggered) vs base rate P(wrong), P(triggered |
  wrong), and Δ inside vs outside our 4 drawdown episodes from research/krejzac/dd_who.py (live only).
- Decision (M1 primary, K 0.0195, history proxy vs live re-clear, all days):
  Tier A: t_hist ≥ 2, live Δ ≥ 0 at all three K, ex-top-5 > 0 on both.
  Tier B: same sign history & live, z = (t_hist + t_live)/√2 ≥ 2, no half with t < −1.
  Else KILL. "Promising" only if Tier B is plausible on both history and live. M2 is judged by the same rule, reported
  as secondary. No threshold or factor search. lag1 stays ON (not touched).

## RESULTS
(appended after running run.py live / hist, then eval.py)

Run 2026-11-29: `run.py hist`, `run.py live` (data/dayside2_size/{hist,live}.parquet), `leaders_feats.py`
(ŷ_free features), `eval.py` → out_eval.txt. Base reproduces dayside_commit exactly (history base Δ = 0.0 on all 549 d;
live base +5,728 €/d, same 503 d).

**Repo note.** While this ran, commit 6d5dfea deleted research/dayside_{leaders,commit,...}, research/sf_mayjun,
research/sf_shadow and research/overlay/hist_shat.parquet, plus runs/research/sizing/rec_*.parquet. run.py imports
research/sf_mayjun/cf.py, which is recoverable at commit a878ec9. leaders_feats.py is a copy of
dayside_leaders/a_data.py (db8e918) whose history Ŝ comes from data/dayside2_size/hist.parquet (same hist_shat), because
rec_*.parquet is gone. This study evaluates the round-1 frame (60 MW v2rs ladder book). It does not evaluate the
current bot (β = 0.10 conviction sizing, commit 3ae1c1e).

**VERDICT: KILL (M1 and M2). Not promising.** Nothing to deploy.

### Trigger quality (does it find wrong-direction days?)
| | trig share | P(wrong \| trig) | P(wrong \| not trig) | P(trig \| wrong) | P(trig \| right) | base on trig days |
|---|---|---|---|---|---|---|
| M1 hist | 0.350 | 0.469 | 0.412 | 0.380 | 0.327 | +8,110 €/d |
| M1 live | 0.348 | 0.531 | 0.393 | 0.419 | 0.292 | +2,170 €/d |
| M2 hist (cover 0.78) | 0.120 | 0.621 | 0.397 | 0.222 | 0.102 | +6,735 €/d |
| M2 live (cover 0.74) | 0.089 | 0.622 | 0.462 | 0.156 | 0.088 | −1,648 €/d |
Both triggers lift the wrong-day rate by 6–22 pp. M1 fires on 47 % of the 119 live one-sided wrong days. Still, the base
book makes money on triggered days in 3 of 4 cases. One reason is that minority hours hedge: being wrong on the day
mean does not mean losing on the day. So halving loses on average.

### Paired Δ (half on triggered days − base), all days, K 0.0195
| rule | history proxy 549 d | live re-clear 503 d | live 20 MW era (152 d) | live 60 MW era (351 d) | z |
|---|---|---|---|---|---|
| **M1** | −1,318, t −3.91, ex5 −1,601, mo 4+/14−, halves t −2.23/−3.24 | −250, t −0.58, ex5 −692, mo 9+/8−, halves −0.97/+0.19 | −1,179, t −1.32 | +152, t +0.32, ex5 −364 | −3.17 |
| M2 | −372, t −2.62, ex5 −494, mo 4+/11−, halves −2.86/−0.92 | +98, t +0.56, ex5 −159, mo 7+/6− | +239, t +0.64 | +37, t +0.19, ex5 −256 | opposite signs |
At live K 0.0087 / 0.028: M1 −318 / −197, M2 +86 / +107. No sign changes.
History by year: M1 2023H2 −1,180 (t −2.20), 2024 −1,388 (t −3.23). M2 −378 / −369.

### Drawdown episodes (research/krejzac/dd_who.py, 4 × 30 d, live K 0.0195)
- M1: inside +597 €/d (t +0.59, trig 0.39), outside −516 €/d (t −1.10, trig 0.33). By episode ΣΔ: +20k, +43k, +56k, −48k.
  On one-sided wrong days it gains +715k. On one-sided right days it loses −708k, so the net is about zero.
- M2: inside +442 €/d (t +1.45), outside −10 €/d. Only 8 triggered days fall inside the episodes.

### Reading
Tier A fails: t_hist is negative for both rules. Tier B fails: M1 is negative in both periods (z −3.17), and M2 has
opposite signs. M1 does help a little inside drawdowns, but it pays the same amount back on right-direction trend days.
Halving is the same mechanism as the C3 shrink that dayside_commit already killed: our edge on a disagreement day is
still positive in expectation. Do not retry fixed-factor day downsizing on day-direction disagreement signals.
