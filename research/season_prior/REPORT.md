# Seasonal prior for the load-forecast error on v2rs: verdict HOLD at 60 and 180 MW

2026-11-28 ~23:50 CET. Question: should live v2rs get a seasonal prior for the load-forecast error
(sin/cos(2π·doy/365.25), K=1/2, targeted at the load-imbalance part of Ŝ, optionally hour×K=1 on D̂)?
Background: note `sf-seasonal-summer`.

## Verdict
- **HOLD at both 60 MW and 180 MW.** Do not deploy.
- On the full 550-day DA-curve + self-impact gate, every variant is noise on top of v2rs: t between −0.16 and 1.2.
- Even a look-ahead fit on 2024 itself (`L2_fit24`) adds only +145k per year at 180 MW (t 0.30). So the problem is not overfitting. v2rb's drift (EWMA, hl 10) plus v2's `recent_h60/h14` already absorb the slow seasonal level. Over 2024 the daily corr(prior, s − Ŝ_v2rb) is only 0.07.
- The 2025 live replay looks good: +7.8k/day at 180 MW, t 2.1. But 68 % of the gain comes from 3 days, the flip days 03-16/17 and 03-29. Without the top 3 days, t is 1.2 at 180 MW and 0.3 at 60 MW.
- The replay covers 82 days, 01-24..01-26 and 03-15..06-05. February is missing: the live stores have no Ŝ/D̂ there.
- The ready variant, if coordination wants it anyway: `bot/strategy_v2rss.py` with K=2 and `SF_V2RSS_K=0` as the kill switch. It is checked (see Implementation) but **not wired** into `bot/strategy.py`.

## Method (gate-legal)
- Signal: the recorded v2rb walk-forward, `runs/research/sizing/v2rb/rec_*.parquet` (Ŝ_v2r + drift, D̂, v2rd bias), over 2023-07..2024-12.
- Settlement: `research/sizing/evaluate.py`, book `agg20_0.5` (= live v2rs), 10 orders, DA curves, k_real 0.0195. The base reproduces 8.157M / 18.844M (60 / 180 MW).
- Prior: `research/season_prior/prior.py`.
  - OLS of the daily mean of dL = (actual − DA view) load on [1, sin, cos(kω·doy)], fitted on days ≤ D−2. The intercept is dropped.
  - × c_L, the structural lstsq coefficient, ≈ 21.2 EUR/GW, fitted on rows < D−1.
  - The prior needs ≥ 365 days of history. In the walk-forward it is therefore **off until 2024-01** (2023H2 = base), and 2024 is a true OOS year fitted only on earlier data.
- Drift: v2rb's drift is recomputed against Ŝ_v2r + prior, as the strategy does it. Without this the drift fights the prior; that is variant `L2_nodr`.
- DA shape (`_da`): hour × [sin, cos] on the DA − D̂ − bias residual. It needs 365 recorded days, so it is active only from 2024-07.
- Live replay: `research/season_prior/live_replay.py`.
  - Inputs are read-only copies from the VM of `v2rb_shat.jsonl`, `v2rd_dhat.jsonl` and `pnl.jsonl`.
  - Prior coefficients are frozen on the whole archive.
  - Our own impact is removed, as in `research/sizing/live_replay.py`.
  - Solar adjustment and fuel are not modelled; they are the same on both sides.

## Numbers
### 550-day walk-forward, paired vs v2rs
Δ in EUR. The t-stat is over paired daily differences. The prior is active only in 2024, so Δ for 2024 = the total Δ.

| variant | 60 MW Δ total | t | 180 MW Δ total | t | 180 ΔmaxDD | 180 Δ/day DJF / MAM / JJA / SON 2024 |
|---|---:|---:|---:|---:|---:|---|
| L1 (load K=1) | +16k | 0.11 | +58k | 0.16 | −56k | −1684 / +3198 / −2771 / +1891 |
| **L2 (load K=2)** | +91k | 0.51 | +119k | 0.25 | +70k | −3721 / +2911 / +832 / +1248 |
| L1h (K=1 × hour) | +70k | 0.51 | +139k | 0.39 | −76k | −1904 / +3508 / −2911 / +2829 |
| L2 + DA hour×K1 | +99k | 0.57 | +175k | 0.37 | +70k | −3537 / +2911 / +1060 / +1445 |
| L1 + DA hour×K1 | +26k | 0.19 | +139k | 0.38 | −56k | −1203 / +3198 / −2481 / +2006 |
| L2, drift not recomputed | +68k | 0.25 | +129k | 0.17 | +43k | −6237 / +6834 / −694 / +1450 |
| L2 × 0.5 | +18k | 0.20 | +47k | 0.19 | +35k | |
| L2, phase −30 / −15 d | +42k / +67k | 0.26 / 0.40 | +119k / +128k | 0.25 / 0.27 | | |
| L2, phase +15 / +30 d | +16k / −30k | 0.09 / −0.16 | +78k / +34k | 0.16 / 0.07 | | |

Base v2rs:
- 60 MW: 8.157M, maxDD −185k, worst day −82k.
- 180 MW: 18.844M, maxDD −632k, worst day −252k.
- The prior changes the worst day by only −4k to −18k.
- Last 30 / 90 days, all variants: −35..−230k at 180 MW, so the prior is negative in Q4 2024.

Phase: shifting the prior **later** (+15/+30 d) is worse. Earlier is neutral. Neither direction is a clear optimum.

### Overfit check (frozen fit on one year, applied to the other)

| variant | 2024 Δ/day at 60 MW | t | 2023H2 Δ/day at 60 MW | t | 2024 Δ/day at 180 MW | t | 2023H2 Δ/day at 180 MW | t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L2 fit 2023 → test 2024 | +251 | 0.55 | +640 (look-ahead) | 1.25 | +273 | 0.22 | +292 | 0.20 |
| L2 fit 2024 → test 2023H2 | +361 | 0.74 | +648 | 1.18 | +396 | 0.30 | +269 | 0.17 |

- The fits are stable: 2023 and 2024 give the same curve.
- In 2023H2, daily corr(prior, residual) is −0.01..−0.02.
- So there is no overfit, but also nothing to fit: on top of v2rb the prior has no edge.

### Live replay 2025 (82 days: 01-24..26 and 03-15..06-05)

| | 60 MW Δ/day | t | 180 MW Δ/day | t | 180 total base → prior | 180 maxDD base → prior | Δ March / April / May (180) |
|---|---:|---:|---:|---:|---|---|---|
| L1 | +1252 | 1.03 | +5954 | 2.08 | 2.59M → 3.08M | −913k → −727k | +297k / +50k / +147k |
| **L2** | +2032 | 1.48 | +7820 | 2.08 | 2.59M → 3.23M | −913k → −581k | +516k / +57k / +65k |
| L2 + DA | +2070 | 1.53 | +7837 | 2.10 | → 3.23M | → −578k | +513k / +52k / +94k |
| L1 + DA | +1386 | 1.16 | +6142 | 2.21 | → 3.09M | → −706k | +314k / +49k / +165k |

- L2 at 180 MW: +153k on 03-16 and +184k on 03-17, the flip days. That is the lag-1 failure from `sf-march-flip`.
- In April and May the drift recomputed against Ŝ + prior cancels about half of the prior. sh_p − sh_b ≈ +5..+7 against a prior of −12..−6.

## Q4: May→June and October transitions
- **May→June 2024, K=2 helps.**
  - Base at 180 MW: May +2.82M, June **−100k**.
  - L2: May +201k (t 3), June **+114k** (t 2).
  - K=1 fails here: L1_da gives June −224k. K=1 cannot express the June jump, so it only makes sense with K=2.
- **October 2024: small and noisy.** L2 +31k, L1_da +85k at 180 MW, t ≈ 0–1. October 2023 cannot be tested (no season yet).
- **The cost: December 2024 at 180 MW is −243k** (L2, t −2). Winter 2024 DJF is negative for all variants (−1.2..−3.7k/day at 180 MW).
- Net effect: the prior gains in spring, loses in winter, and its yearly sum is ≈ 0.

## Risks if it is deployed anyway
- The live expectation rests on 2 flip days. On the walk-forward the yearly value is ≈ +0.3k/day at 180 MW, with sd ≈ 1.2k/day.
- From 00:00 CET, 60 MW covers about 2025-08..2026-12 and 180 MW about 2026-12..2028-12. Both span full years, so the winter loss (Dec) counts as much as the spring gain.
- The prior is a constant bias (Feb–May −6..−13 EUR, a sell tilt). The rivals hold the same tilt, so a crowd effect at 180 MW is not modelled.

## Implementation
`bot/strategy_v2rss.py`:
- Wraps `strategy_v2rs.decide`. For the duration of one call it swaps `strategy_v2r.predict` (+prior), `_v2rb_core.record` (−prior) and `_v2rb_core.store` (+prior).
- The effect: the drift is computed against Ŝ + prior, while `runs/live/v2rb_shat.jsonl` keeps raw Ŝ_v2r, so a rollback is clean.
- Kill switch: `SF_V2RSS_K=0`. Scale: `SF_V2RSS_SCALE`.

Checks over 2024-02-20..04-05 at 60 MW / 10 orders through `bot.run.clip`:
- `SF_V2RSS_K=0` gives the same 10,950 orders as v2rs.
- With K=2, the recorded Ŝ store equals v2rs's up to 7e-15.
- prior(2024-04-01) = −12.5 EUR, the same value as in the replay.

## Files
- `research/season_prior/prior.py`: the prior.
- `build.py`: the variants on the recorded signal.
- `report.py`: the paired table.
- `live_replay.py`: the 2025 replay.
- Outputs are in `runs/research/season_prior/`, which is not in git.
