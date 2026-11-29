# sf_breaks: which part of the v2 forecast fails on live data, Jul–Oct 2025

This is read-only. Nothing was deployed. Data: get_round_data 2025-01-01..10-27 in /tmp/sfrefit (fetch.py extended), the live VM `v2rb_shat.jsonl` (logged Ŝ), and a frozen history-only v2 fit with no extras (`breaks.py`). Outputs: `out.txt`, `level_out.txt`, `hours_out.txt`.

## Verdict
**No single component broke in July.** The imbalance→spread mapping still holds. The imbalance forecasts were weak before and are weak now. What changed is the **spread regime**:
- Apr–Jun had 58–62 % negative hours. In that period Ŝ's hit of 0.60 was no better than "always short" (0.61, 0.59, 0.58 by month).
- Jul–Oct has 46–54 % negative hours, so the level edge is gone. Within-day shape skill fell from corr 0.14–0.23 (Apr–Jun) to about 0 (Jul–Oct: 0.02 / 0.13 / −0.01 / −0.07).
- The loss sits in **night and shoulder hours (17–07 UTC)**. Ŝ keeps a negative night profile (−2 to −4) while realised is about 0, and its hit there is 0.40–0.47.

## 1. Imbalance ridges (corr ê vs e, by month)
| | Jan–Jun | Jul | Aug | Sep | Oct |
|---|---|---|---|---|---|
| solar | −0.11…0.41 | 0.03 | 0.33 | 0.05 | 0.15 |
| wind | 0.12…0.38 | 0.37 | 0.27 | 0.30 | 0.41 |
| load | −0.07…0.28 | 0.05 | 0.02 | 0.02 | 0.25 |
| thermal | 0.24…0.46 | 0.30 | 0.32 | 0.30 | 0.32 |
Monthly bias is ≤ ±0.5 GW. Neither correlation nor bias shows a step change at July. Corr(c·ê, y) is 0.00–0.35 in every month, so the structural column never carried much.

## 2. c mapping on REALISED imbalances
corr(c·E_real, y) by month, Jan–Aug: 0.96, 0.97, 0.97, 0.96, 0.96, 0.96, 0.97, 0.94. **Sep 0.90 and Oct 0.93.** The slope was about 1.0 through Aug, then 0.86 (Sep) and 0.90 (Oct). The monthly refit c is stable for solar, wind and load (−16…−20, +19…+22). Thermal falls to −3.7 in Oct against −10.8 in history. The mapping weakens a little in Sep/Oct but still holds.

## 3. Ŝ (logged live) by month
hit: Apr 0.62, May 0.60, Jun 0.59, Jul 0.47, Aug 0.48, Sep 0.50, Oct 0.48. P(y<0) over the same months: 0.62, 0.61, 0.58, 0.54, 0.46, 0.47, 0.48.
Day-mean corr: Apr–Jun 0.42 / 0.21 / 0.30, Jul–Oct −0.09 / 0.05 / 0.09 / 0.01.
By hour in Jul–Oct: hours 00–07 and 18–23 hit 0.39–0.50. Hours 08–16 hit 0.49–0.58. Ŝ misses the 10–11 UTC peak (y +21/+16 against Ŝ +3) and overshoots 06–07 (Ŝ +8/+9 against y +4/+2).

## 4. Ŝ error decomposition, Jul–Oct (err = y − Ŝ_log, sd 58)
| | wind | solar | load | thermal | mapping residual |
|---|---|---|---|---|---|
| share of var(err), Jul–Oct | **0.37** | 0.31 | 0.12 | 0.02 | 0.13 |
| share, Apr–Jun | 0.36 | 0.42 | 0.10 | 0.02 | 0.07 |
The five terms together give R² 0.96. Oracle test (replace ê_tech with realised): wind lifts the hit from 0.48 to **0.71** and solar to 0.58. The wind imbalance error is the largest single error term. Its share is unchanged from Apr–Jun, so it is the ceiling, not the break. The mapping residual's share doubled (0.07 → 0.13), which matches the Sep/Oct weakening.

## Fix hypothesis, tested in 2 minutes (proxy q = sgn·min(60, |Ŝ|/0.039))
**Trade only hours 08–16 UTC** (`hours_out.txt`):
| | h08–16 | other hours |
|---|---|---|
| Apr–Jun | +726k (t 3.1) | +711k (t 3.6) |
| Jul–Aug | +162k (t 0.7) | **−243k** (t −1.2) |
| Sep–Oct | −3k (t 0.0) | **−170k** (t −1.2) |
The pattern from Jul–Aug carries into Sep–Oct, which works as a holdout. The off-hours lost money in both live periods. Neither result reaches t 2.
Tested and failing: an hour-wise drift EWMA (hl 10, k 0.5 or 1) reduces Jul–Oct proxy PnL by about 76–80k.

## LAG1_ENABLED=False (23:34 UTC)
Not visible. The change postdates every settled hour in this data (≤ 10-27). γ is the lag-1 overlay; this analysis has no read on it.
