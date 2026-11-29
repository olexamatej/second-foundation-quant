# sf_r6_180: read-only check kit for the first settled 180 MW days

Research only. Nothing deployed, no orders, no sf-* service touched, no edit under `bot/`. GETs only, ≥ 0.25 s apart.
Any change this kit triggers is a **proposal**. Deploying it needs the user's explicit yes.

## When 180 MW starts and how we'll know
- Schedule (`kit/03_competition-start.md`, confirmed by `GET /api/game/status`): the game started at **2026-11-28 19:00 UTC**. The 180 MW block is elapsed **8:00–12:00**, i.e. **03:00–07:00 UTC (04:00–08:00 CET) on 2026-11-29**. It has 20 s rounds, 10 orders/side and 720 rounds (1 + 210 + 480 + 720 = 1411).
- In game days: at 01:36:00 UTC, round #524 was delivering 2026-06-08 with 30 s rounds. If there are no pauses, the first 180 MW round is **#692**, delivery ≈ **2026-11-23**. A pause or void moves that earlier, because the elapsed clock keeps running. So do not hard-code the day.
- **How we'll know:** the round brief's `order_constraints.max_buy_mw_per_product` / `max_sell_mw_per_product` = **180.0** (also `current_round.order_limits` in `/api/game/status`), and `round_interval_seconds` = 20. Afterwards, `cap_mw` = 180 in failover `api/teams/day`, and the logged book in `runs/live/pnl.jsonl` holds > 60 MW per hour-side. check.py warns if the logged book does not fit `--cap`.
- **Settlement lag:** day D's curve is released while round D+1 is open, and D is fully realised by round D+2's gate. That is about 2 rounds = **40 s**. The wall clock for N settled days is therefore tiny: N = 5 by ≈ 03:03 UTC, N = 10 by ≈ 03:05, N = 30 by ≈ 03:12, N = 60 by ≈ 03:22. Each 180 MW day is 1/720 of the phase, so waiting to N = 10 costs ~1.4 % of it and waiting to N = 30 costs ~4 %.

## Usage
```bash
cd /home/dev/projects/personal/second-foundation-quant
# first settled 180 MW days D0..D1 (D0 = first delivery day with cap 180 in the brief/log):
.venv/bin/python -I research/sf_r6_180/check.py --from D0 --to D1 --cap 180 --fetch
# dry run on 60 MW, reproduces sf_r5_nh (needs research/sf_r5_nh/out/shat_full.parquet and /tmp/sfrefit_nh):
.venv/bin/python -I research/sf_r6_180/check.py --from 2025-07-31 --to 2026-04-25 --cap 60 \
    --shat research/sf_r5_nh/out/shat_full.parquet --h13-from 2026-01-26 --rd-dir /tmp/sfrefit_nh --no-teams
```
- `--fetch` downloads the curves for D0−8..D1 into `data/orders_decode/curves/` (skips files on disk) and round data in 3-day chunks into `/tmp/k180/rd`. Team day PnL comes from the public failover `https://sf.krejzac.cz/api/teams/day`; if that is down, the team table is skipped.
- Runtime: about 30 s for 13 days including fetch, about 40 s for 253 days offline.
- Without `--shat`, the traded Ŝ is **inverted from the logged book**: Ŝ = sgn·(A − D̂ − b). A is the passive-half anchor (`sf_r5_nh/prep.anchor`), D̂ comes from `runs/live/v2rd_dhat.jsonl` and b from `bot.strategy_v2rd.bias`. Against the recomputed s_final on 01..04/2026 (2316 h) it agrees in sign on 98.8 % of hours, corr 0.989, |err| < 0.05 on 70 % of hours. Most misses are hours where the recompute itself does not rebuild the logged book.

Output sections:
- **[1] crowd:** sd of hourly and day-mean decoded net, MW per € of Ŝ, corr, agreement with sign(Ŝ).
- **[2] K, both ways:** br = 2023–24 fundamentals-imbalance mapping residual ~ net (hour and day); cr = spread ~ Ŝ + net, pooled, day-FE and day level; plus cr's naive row without an Ŝ control. Tax share = K_br·slope.
- **[3] edge:** sign(Ŝ)·spread and our logged €/day by |Ŝ| bucket (<5, 5–10, 10–13, 13–25, 25+), by crowd-agreement quartile (crowd·sign(Ŝ)), and the cross table.
- **[4] re-clear:** paired daily Δ vs live H13 at K_self 0.0087 / 0.02 / 0.028: mean, t, ex-top-5, days +/−.
- **[5] teams:** day PnL table and our rank.

## PRE-REGISTRATION: decision rule for the first 180 MW days (written before any 180 MW data exists)
Window: the first N settled 180 MW days with a logged full book. Baseline = live H13 as logged; the re-clear reproduces it.
Pre-registered variants (fixed; no others count): **V1** flip |Ŝ|<6, **V2** flip |Ŝ|<13, **V3** cut |Ŝ|<13, **V4** half size (cap 90), **V5** Ŝ − 0.029·net_hat, **V6** Ŝ − 0.0145·net_hat. net_hat is walk-forward: a ridge fitted on prior 180 MW days of the window (≥ 3 days), otherwise the 60 MW Ŝ-only fit × 3. "no H13" is printed for information only and is never a trigger.
Mechanism flag **M** = (br tax share K_br·slope > 1.0 AND corr(Ŝ, spread) < 0). This is the nh prediction that the crowd over-shoots the consensus at 180 MW.

**At N = 5 (≈ 03:03 UTC): emergency check only.**
- Trigger: baseline mean < −20 k€/day AND ≥ 4 of 5 days negative.
  → Propose **V4 half size** to the user as damage control, if V4 Δ > 0 on ≥ 4/5 days at all three K_self. Half size is the variant that assumes the least about direction.
  → If M holds and V2 or V5 is also Δ > 0 on ≥ 4/5 days at all three K, state it as a lead for N = 10. Do not propose a direction change at N = 5.
- Otherwise: no proposal; report the [1]/[2] numbers.

**At N = 10 (≈ 03:05 UTC): propose a change only if all of these hold for one variant:**
1. paired daily Δ t ≥ 3.0 at **all three** K_self. 6 variants with df 9 gives a Bonferroni one-sided t ≈ 3.1; the AGENTS gate is 2.5.
2. ex-top-5 > 0, and ≥ 7 of 10 days positive.
3. for V1/V2/V5/V6 (direction changes): M holds. For V4: the baseline mean is < 0.
4. if several pass, the one with the largest minimum-over-K t.
5. history sign check, run by the main thread before the proposal: V1–V4 on the 550-day engine (`research/leaders60/bt.py`) at cap 180, where Δ must not be negative. V5/V6 cannot be history-tested (no crowd in history), so label them **live-only**.
- If nothing passes: keep live, and re-run the same rule at **N = 30 and N = 60** with the same thresholds. At N ≥ 30 the t bar is 2.7.
- **Keep-live confirmation:** if the baseline mean is > 0 and M is false, no 180 MW-specific change is needed. Then report that the 60 MW KILLs still stand.
- **Never** trigger on the "no H13" line or on any variant not listed above (`sf-no-recent-window-flips`).

## Dry run (60 MW, 07-31..04-25, pretending it is the new phase): `out_dry60.txt`
253 days, 4484 hours, rebuild-exact share 0.901, Ŝ from sf_r5_nh's parquet. Reproduces sf_r5_nh, sf_r4_br and sf_r4_cr:

| quantity | check.py | earlier report |
|---|---|---|
| baseline H13 re-cleared (K 0.02) | **+3462 €/d** | nh +3.47k/d (252 d, 4466 h) |
| crowd sd hour / slope / corr | 495 MW / **18.7 MW per €** / 0.77 | nh 453–514 / 18.5–18.9 / 0.76–0.77 |
| K br (residual ~ net), hour / day | **+0.0292** (t 59.5) / +0.0316 | br 29.4–29.8 €/GW |
| tax share K_br·slope | **0.54** | nh 0.54–0.55 |
| K cr (spread ~ Ŝ + net), pooled / day-FE / day | +0.0028 / −0.0006 / +0.0052 | cr +0.006 / +0.001 |
| naive (spread − Ŝ) ~ net | +0.025 (t 13.6) | cr: the spurious ≈ 0.02–0.03 |
| corr(Ŝ, spread) / corr(Ŝ, spread + 0.029·net) | +0.085 / +0.258 | nh +0.07 / +0.24 (new window) |

**The two K methods still disagree (0.029 vs ≈ 0).** They answer different questions:
- br's K is the team net's loading on the part of the spread that fundamentals do not explain.
- cr's K is the net's effect after controlling for Ŝ. Net ≈ 18.7·Ŝ, so the two are nearly collinear, and the Ŝ coefficient absorbs the crowd term (b_Ŝ = 0.30 vs ≈ 0.7–0.8 against fundamentals).

At 180 MW, read both: if the crowd scales up, br's tax share is the number that predicts whether the sign book flips. That is why M uses K_br.

Re-clear vs live H13, all 253 days, at K 0.02 (all three K in the file):

| variant | Δ €/d | t | ex5 | days +/− |
|---|---|---|---|---|
| V1 flip \|Ŝ\|<6 | −959 | −1.29 | −400k | 107/105 |
| V2 flip \|Ŝ\|<13 | −2646 | −1.81 | −1030k | 108/128 |
| V3 cut \|Ŝ\|<13 | −392 | −0.50 | −296k | 112/120 |
| V4 half size | −1458 | −1.48 | −591k | 118/135 |
| V5 Ŝ − 0.029·net_hat (walk-forward) | +591 | +0.43 | −250k | 128/121 |
| V6 Ŝ − 0.0145·net_hat | +525 | +0.99 | −30k | 128/112 |
| no H13 (info; only differs 01-26..) | +159 | +2.13 | +9k | 32/16 |

At 60 MW no variant meets the N = 10 rule, which is consistent with the earlier KILLs. "no H13" t 2.1 on the H13-era window only is **information, not a proposal**: H13 was deployed on a different paired window (+426/d, t 2.41), and the rule forbids flipping a knob on a recent window.

End-to-end live check (`--fetch`, Ŝ inverted from the book, 2026-05-25..06-06, 13 d, cap 60): `out_e2e_0525_0606.txt`. Rebuild-exact share was 0.974, and the re-cleared baseline equals the logged PnL (+168 €/d). The failover team table works: we rank 6 of 21 over 06-01..06-06.

## 180 MW readiness of the live bot (read from `bot/strategy.py`, `strategy_v2rs.py`, `strategy_v2rb.py`, `strategy_v2rd.py`, `strategy_v2.py`, `run.py`; nothing edited)
OK:
- **Cap** is read per round from `brief["order_constraints"]["max_{side}_mw_per_product"]` (`strategy_v2rd.book`, `strategy_v2r`), and `run.clip` enforces the MW sum and the order count again. There is no hard-coded 60. The `v0` fallback is capped at 20 MW by design.
- **10 orders/side:** `max_orders_per_side_per_product` comes from the brief, giving 5 aggressive + 5 passive tranches. At full size these are 18 MW each, against `MIN_TRANCHE_MW` = 1. At cap 180 the floor-rounded volumes sum to ≤ 180.
- **Size:** q = min(180, |Ŝ|/(2·0.0195)) reaches full size only at |Ŝ| ≥ 7.0 €, against 2.34 € at 60 MW. At 180 MW the book is **no longer sign-only**: hours with |Ŝ| < 7 trade proportionally less (nh: 92 % of hours were at full size at 60 MW).
- **H13** (WEAK_S 13, WEAK_OFF 10) is an € threshold and independent of the cap. NIGHT_OFF 00–05 UTC applies at every cap.
- **Timing:** 20 s rounds; the round opened ~4.9 s after `starts_at` (observed). Decide takes ~1 s, feeds 0.4–0.7 s (6 s cap) and submit ~0.7 s, with ~24 s left at 30 s rounds, so about 14 s will be left at 20 s rounds. Enough.

Risks and gaps, for the main thread:
1. **The cap is not logged.** `NAME` (`v2rs-kguard-nosolar-thermal-nuc-h13-nonight`) and the `runs/live/bot.jsonl` row (`n_orders`, `net_mw`, …) do not record the cap or `order_limits`. It can only be inferred from per-order `mw` in `pnl.jsonl`. Suggested fix: a one-line logging-only change, `row["cap"] = brief["order_constraints"]["max_buy_mw_per_product"]` in `run.play`. It is not order-writing, but it is in a live path, so it needs the user's OK.
2. **The traded Ŝ is not logged.** `runs/live/v2rb_shat.jsonl` holds s_v2r only, without drift, thermal or the v2rd bias. check.py works around this by inverting the book (98.8 % sign agreement). Logging s_final next to s_v2r would make the 180 MW check exact.
3. **Mechanism risk (from nh, unchanged):**
   - If team net scales ×3 at 180 MW (sd ≈ 1.4–1.5 GW) and K_br stays ≈ 0.029, the tax share is ≈ 1.6. The Ŝ-sign book would then lose (nh proxy −43..−51 k/d).
   - This is the main thing the kit tests, through M and V2/V5.
   - Our own book also grows ×3: the 0.0195 ladder K implies ~3.5 €/MWh of own impact at full fill.
4. **Decode at 180 MW:** `decode.extract_day(prods, cap)` treats off-grid steps ≤ cap that appear in few hours as team orders. At cap 180 more thermal-like steps fit under the cap, so misclassification and `ambig` can rise (60 MW: 222 MW/h ambig). check.py prints ambig MW/h; if it is ≫ 600, treat the crowd numbers as attenuated.
5. **A curve-based net_hat in the bot would be tight at 20 s rounds:** the D−1 curve was available ~7 s after round open (nh `latency_probe.py`). V5/V6 would need the Ŝ-only fallback for any round where the GET is late.

## Files
- `check.py`: the kit.
- `out_dry60.txt`: 60 MW dry run.
- `out_e2e_0525_0606.txt`: live fetch end-to-end run.
- `out/`: cache of the history mapping, not committed.
