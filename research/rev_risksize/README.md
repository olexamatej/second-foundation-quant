# rev_risksize: risk-aware ladder sizing on top of the live 2a9c2b4 book

Research only. Nothing in `bot/` was touched and nothing was deployed.

## Pre-registration (written before any result was computed)

**Baseline LIVE** = 2a9c2b4 `NEW` from `research/audit_2a9c2b4/h2h.py`: `convex_mm_ladder(R̂_ew + 0.60·q_book + night/evening jump + load jump, cap, 8/44)`.
**WIDE** = the same centre with the 12/62 ladder (the audit's `NEW-lad`). Every candidate only chooses, per delivery day, between LIVE and a less aggressive book (WIDE, an interpolated ladder, or LIVE at a lower cap). The centre is never changed.

Day-level gate-legal inputs:
- `jz` = wind midnight revision z (mean of 4 forecasters, D 00 − D−1 23, (x−300)/2300), `jlz` = load_forecaster_2 midnight revision /1200 clipped ±4. Both are the same quantities the live book already uses.
- **rz = |jz| + |jlz|** (combined revision size).
- Trailing PnL: the candidate's own path PnL (path-dependent), only days ≤ D−2 (D−1 is not settled at the gate).
- Realised vol: sd of (rt − R̂_ew) over hours with t+1h ≤ gate (D−1 12:00) in the last 14 days ("v14"), divided by the median of v14 over the previous 60 days ("vr").

Thresholds come from the **distribution of the input only** (no PnL): q50/q67 of daily rz over all days 2025-07-31..2027-09-21.

Grid (8 candidates, fixed):

| id | rule |
|---|---|
| A50 | rz ≥ q50(rz) → 8/44, else 12/62 |
| A67 | rz ≥ q67(rz) → 8/44, else 12/62 |
| B50 | trailing 5d PnL (D−6..D−2) < −50k·cap/180 → 12/62 for D, D+1, D+2 |
| B100 | same with −100k·cap/180 |
| C100 | vr > 1.00 → 12/62, else 8/44 |
| C125 | vr > 1.25 → 12/62, else 8/44 |
| **fix variants (used only if the family fails)** | |
| Acont | continuous: ladder interpolated 12/62 → 8/44 linearly in rz/q67(rz), clipped [0,1] (5 levels 0, .25, .5, .75, 1) |
| B100c | B100 trigger, but brake = LIVE 8/44 at cap ×2/3 (120 MW at R3) instead of 12/62 |

Evaluation: 1:1 DA-curve re-clear with own MW stripped (audit machinery), PnL `q·(rt − k·(q − q_own) − cp)`, k 0.02 (main), 0.0087 and 0.028. Real caps (60 MW before 2026-11-23, 180 after).
Windows: R2a (2025-07-31..2026-03-31), R2b (2026-04-01..2026-11-22, 60 MW), R3 by month, R3 H1 (..2027-03-31) / H2 (04-01..08-07), **hist** = 2025-07-31..2027-08-07, **FRESH** = 2027-08-08..2027-09-21 (last day with curves; later curves need the game API, which this research does not call).
Reported per candidate: increment vs LIVE (mean, t, ex-top-5), worst day, max DD, daily Sharpe for candidate and LIVE.

Pass rule (from the brief):
- risk pass: increment t_hist > −0.5 and fresh mean not worse than −0.5 t, and R3 worst day **and** R3 max DD both improve by ≥ 10 % vs LIVE, in hist and fresh.
- mean pass: Tier A (t_hist ≥ 2, fresh ≥ 0, ex5 > 0) or Tier B (same sign hist & fresh, z = (t_hist + t_fresh)/√2 ≥ 2).
- otherwise KILL (after the fix variants).

## Results

Run: `nice .venv/bin/python -I research/rev_risksize/reclear.py` (rows → `data/rev_risksize/rows.parquet`), then `.venv/bin/python -I research/rev_risksize/analyze.py > results.txt`. Full output is in `results.txt`.

Coverage: 773 delivery days, 2025-07-31..2027-09-21. FRESH is 45 days (08-08..09-21), and it contains the live 2a9c2b4 days 09-11..09-21. The bot-off days 10-19..11-02 fall after the last curve, so they are not in the sample.
- Validation: the re-clear of our logged books against the actual PnL gives corr 1.0000 (+2,471 vs +2,472 EUR/d).
- A first pass of `reclear.py` (from an earlier session, before the curve folders finished syncing) built only 450 days. It was thrown away without being analysed. The rerun on the same code gives 773 days with zero skipped hours.

### Headline (k 0.02, increment = candidate − LIVE, EUR/day)

| id | non-LIVE days hist/fresh | R2a | R2b@60 | R3 H1 | R3 H2 | **HIST** (t) | ex5 hist | **FRESH** (t) | z | R3-hist worst / maxDD (LIVE −269k / −411k) | FRESH worst / maxDD (LIVE −223k / −694k) | verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| A50 | 50% / 60% | −344 | −971 | −478 | −527 | −600 (−1.53) | −932 | +491 (+0.22) | −0.93 | −269k / −360k | −218k / −641k | KILL |
| A67 | 67% / 64% | −759 | −1425 | −2239 | −1351 | −1338 (−2.83) | −1679 | −880 (−0.36) | −2.25 | −269k / −360k | −218k / −641k | KILL |
| B50 | 30% / 56% | −666 | −284 | −1583 | −672 | −708 (−2.15) | −1020 | −1132 (−0.44) | −1.83 | −269k / −408k | −218k / −658k | KILL |
| B100 | 17% / 38% | −386 | −108 | −1648 | −446 | −532 (−1.89) | −835 | +299 (+0.14) | −1.23 | −269k / −411k | −218k / −658k | KILL |
| C100 | 52% / 58% | −932 | −1164 | −3572 | −896 | −1468 (−3.18) | −1854 | −570 (−0.25) | −2.42 | −269k / −388k | −223k / −694k | KILL |
| C125 | 5% / 0% | −290 | +3 | −685 | +93 | −199 (−1.52) | −328 | 0 | −1.07 | −269k / −411k | = LIVE | KILL |
| Acont (fix A) | 58% / 64% | −200 | −395 | −841 | −795 | −481 (−2.10) | −675 | −377 (−0.23) | −1.64 | −269k / −405k | −227k / −670k | KILL |
| B100c (fix B) | 17% / 40% | −642 | −105 | −2352 | +479 | −575 (−1.96) | −831 | +3681 (+1.08) | −0.62 | −269k / −411k | **−145k / −500k** | KILL |

- With k 0.0087 and k 0.028, every candidate has the same sign and the same verdict. Examples: B100c HIST −644 (t −2.27) and −615 (t −2.02), FRESH +3172 and +4041. A50 HIST −799 and −459.
- The R3 monthly increments are in `results.txt`. In every family, November 2026 (the first week at 180 MW) is the worst month, at −8k to −16k/d.

### Why it fails

1. **The premise does not hold on the full 773 days.** WIDE (12/62) − LIVE is −2.3k/d (t −3.99) in hist and −0.6k (t −0.20) in FRESH.
   - The audit's "OOS −2.1k" ladder result was 25 days, which is noise. On the 45-day FRESH window the tight ladder is roughly flat.
   - Wherever the brake or the revision gate switches to 12/62, it gives up ~2.3k/d of in-sample edge.
2. **The edge is not concentrated in revision days.** LIVE − WIDE by rz bucket in hist:
   - rz < q50: +1.2k (t 1.5)
   - q50..q67: +4.2k (t 2.9)
   - ≥ q67: +2.9k (t 2.9)

   The tight ladder pays a little more on bigger revisions, but it still pays on small ones. Gating by rz therefore removes positive days.
3. **The tails do not move.** The R3 worst day (−269k) is the same in every family: that day is a big-revision day on which every book loses.
   - A50/A67 cut R3-hist maxDD by 12% (−360k vs −411k), but only by giving up mean (t −1.5 / −2.8). The FRESH worst day improves by only 2%.
   - This fails the risk pass, which needs t > −0.5 and both risk metrics to improve by ≥ 10% in hist and in fresh.
4. **B100c is the only interesting number, and it is fresh-only.** In FRESH, after the 08-31..09-07 loss streak, the brake to LIVE at 120 MW cuts the worst day −223k → −145k and maxDD −694k → −500k, at +3.7k/d (t 1.08).
   - In hist the same rule is −575/d (t −1.96), and the hist worst day and maxDD do not change.
   - This is the classic shape of one regime fitting one brake. Same sign in hist and fresh is not met, so it is not Tier B.
   - Do not switch it on based on this window (see the no-recent-window-flip rule).

**Verdict: all 8 KILL (including both pre-registered fix variants).** The 2a9c2b4 8/44 ladder at full cap stays. Sizing it down by revision size, by a trailing-PnL brake, or by realised R−R̂ vol costs mean and does not cut the R3 tail. The tail comes from days that every book loses, not from ladder aggressiveness.
