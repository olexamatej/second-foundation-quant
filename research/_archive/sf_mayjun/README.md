# SF May–June 2026 gap: decomposition and counterfactual knobs

This is read-only research. There is no bot/ change, and no variant passes.

**Verdict:** keep the live config as it is: solar off, night off, H13 on, WIND_LEVEL off, lag1 on. The May–June solar loss is gone in July, so it looks transient. The best remaining candidate is F20 (full book at +20 when |Ŝ| ≥ 20). It is tiny and already forward-shadowed by sf_shadow.

**⚠ Live-ops finding.** Since about 2026-06-22 a second writer has been submitting orders on our account.
- runs/live/bot.out shows `submit 409 revision_conflict` on many rounds.
- On days where our bot did submit, the settled book is a revision-2 book of 240 orders that includes hours 00–05. Example: 06-23, where our bot logged 180 orders with the night dropped.
- 25 of 34 settled days since 06-22 are revision 2. Night fills appear on exactly the days whose book doesn't match ours.
- Rebuilt-book parity falls from 0.97 (03-05..06-21) to 0.17 (06-22..07-16).
- So the July live PnL is **not** our current config. The parent agent has been notified.

## 1. Where the gap comes from

The source is `decomp.py` → `out_decomp.txt` and `gap.py` → `out_gap.txt`. Data is the exact krejzac daily and hourly PnL.

| window | us k€/d | median | top5 mean | gap top5−us |
|---|---|---|---|---|
| CTRL 2026-03-05..05-03 | 3.3 | −1.7 | −1.4 | −4.6k (t −1.2) |
| MJ 2026-05-04..06-07 | 7.9 | 11.5 | 17.8 | **+9.8k (t +2.4)** |
| JUL 2026-06-21..07-20 (hold-out) | 16.0 | 9.7 | 11.2 | −4.8k (t −1.2) |
| S25 2025-05-04..06-30 (20 MW) | 4.9 | 4.8 | 5.5 | +0.6k (t +0.5) |

Inside MJ, 05-04..05-09 made +40k/d and 05-10..06-07 made +1.3k/d.

- **Big one-way days carry the gap, not solar hours and not the dropped night.**
  - We split MJ days into terciles by |mean spread|.
  - On the one-way tercile (12 days) we made 22.2k/d against the top5's 39.5k/d. That tercile holds about 207k of the gap. The low tercile holds about 106k and the middle about −3k.
  - Leaders' daily PnL correlates with the full-buy PnL at −0.77 to −0.83 in every window. They carry a structural short tilt.
  - That tilt lost in buy-leaning CTRL (mean spread +3.9 €/MWh) and paid in sell-leaning MJ (mean spread −6.0).
  - Over CTRL+MJ combined, the top5 make about 5.7k/d against our 5.0k/d. Els makes about 8.4k/d.
- **Side.** In MJ the short side earned +7.8k/d and the long side +0.1k/d (buy hit 0.46). Our hourly mix has correlation −0.71 with full_buy, so we are short-leaning too, just less one-way than the leaders.
- **Solar hours (09–15 UTC).**
  - Over MJ as a whole they made +4.3k/d (t +0.9). Over 05-10..06-07 they made −1.2k/d, which is the peer's "solar-driven hours" loss.
  - In July the same block made **+11.5k/d (t +2.7)**, with solar-dominant hours at +7.7k/d. The loss did not persist.
- **Night (00–05).** Re-trading the night would have added +736 €/d in MJ26 (t +0.7). Without the best 5 days it is −889 €/d. The gap is not there.

## 2. Counterfactual books

`cf.py` and `cf_oos.py` → `table.py` → `out_table.txt`. `tiers.py` → `out_tiers.txt`.

**Method.**
- This is the sf_shadow re-clear: remove our live orders from the released DA curve, add the variant's tranches, clear, then compute realised − K·net with K = 0.0195. Results are insensitive to K over 0.0087–0.028.
- The 2026 rebuild matches the bot: 104 of 105 days re-clear within €1 of actual PnL, and Ŝ diff is 0. The one exception is 04-15, a booking made without feeds after a 429.
- In 2025 our krejzac net is removed as a price-insensitive order, and the variant is evaluated at 20 MW with 1 order, and at 60 MW with 10 orders.

**History.**
- `hist.py` → `histtab.py` → `out_hist.txt`: 550 days (2023-07..2024-12) at 60 MW with 10 orders.
- It uses the recorded v2rb Ŝ (with drift) and clears with the leaders60/bt.py engine through the bot's own `strategy_v2rs.ladder`.
- The engine has no crowd model, and history has no thermal or wind replay.

**Variants (pre-declared).** live = the current config.
- `solar`: SF_V2RB_SOLAR on.
- `night`: trade 00–05.
- `h13off`: H13 off.
- `wind`: WIND_LEVEL on.
- `k1c30`: drift K 1.0 with cap 30.
- `s25cfg`: solar + night.
- `f20`: full book at +20 when |Ŝ| ≥ 20.

Δ(variant − live) is in €/day. Cells read mean (t) [mean without the 5 best Δ days].

| variant | CTRL26 | MJ26 | JUL26 hold-out* | history 550 d | hist May–Jun 2024 | S25 @20 (03-05..09-30) | S25 @60 | Tier |
|---|---|---|---|---|---|---|---|---|
| solar | −2241 (−1.7) [−3924] | +4626 (+1.8) [+579] | +594 (+0.4) [−2100] | +459 (+1.21) [+4] | +731 (+0.5) | +89 (+0.4) | −147 (−0.2) | **fail** |
| night | −430 (−0.3) | +736 (+0.7) [−889] | −1212 (−0.6) [−4689] | +3551 (+9.5) [+3276] | +5496 (+4.5) | +221 (+1.0) | +331 (+0.5) | **fail**† |
| h13off | +497 (+1.8) | −331 (−1.4) | −31 (−0.1) | −160 (−2.23) | −328 (−2.0) | n/a | −347 (−2.6) | keep H13 |
| wind | −866 (−0.6) | −748 (−0.8) | −166 (−0.1) | archive −261 (sf60_diag) | — | +255 (+1.4) | +656 (+1.2) | **fail** |
| k1c30 | −1109 (−1.0) | −1155 (−2.1) | −969 (−0.7) | −257 (−0.9) | +1384 (+1.4) | +149 (+1.1) | +176 (+0.5) | **kill** |
| s25cfg | −2622 (−1.5) | +5571 (+2.1) [+1470] | −668 (−0.3) | +3983 (+7.7) | +6232 (+3.6) | +369 (+1.3) | +419 (+0.5) | **fail**† |
| f20 | +65 (+0.3) | +241 (+0.5) | +7 (+0.0) | +69 (+1.50) [−5] | +259 (+1.3) | 0 | +210 (+2.2) | fail (z 1.43); best candidate |

\* For July the baseline is the rebuilt current config. The actual settled books came from the second writer, so July is a hold-out for the knob effect, not for actual PnL.

Tier z values, computed as (t_hist + t_live)/√2:

| variant | z with 2026 live 03-05..06-21 | z with 2025 @60 |
|---|---|---|
| solar | +1.28 | +0.71 |
| f20 | +1.43 | +2.63 |
| night | +6.8 | +7.1 |

**†Night.**
- The z is driven entirely by history (t +9.5, all 18 months positive), and that engine has no crowd or impact model.
- The knob's original reason (e43a749, research/sf180_search) was the live 60 MW sample 07-31..02-10: full book minus night-off = **−2.0..−2.1k/d (t −2.2..−2.4)**. That is a catastrophic sub-window.
- Every live 60 MW sample since is flat to negative:
  - 12-15..02-10: −0.8k (t −0.4);
  - 03-05..06-21: +92 (t +0.1), −843 without the best 5 days;
  - July: −1212.
- research/sf60_h6 already showed this exact history-vs-live disagreement.
- Live is not the same sign with any strength, and there is a catastrophic live sub-window, so Tier B fails. Re-opening the night on history alone would also be a flip against the knob's own evidence.
- s25cfg inherits all of this.

## 3. The solar suspicion, tested

- **Original reason (483dbfc, solar_live_eval).**
  - Live 2025-01-29..05-12: ON−OFF = −473 €/d at 20 MW (t −1.72) and −1,058 at 60 MW.
  - Flip-hour hit rate 36.6% on 134 hours (p 0.001), with the loss in 09–15.
  - History (solar180) was weak: at 60 MW, +219k over 550 days (t 0.96). May 2024 lost 100.6k and June 2024 gained 112.5k.
- **Re-test here.**
  - 550-day history: +459 €/d (t 1.21). Without the best 5 days it is about 0. 13 of 18 months are positive, and the worst month, 2024-10, lost 129k.
  - 2025 season (03-05..09-30): +89 €/d at 20 MW and −147 at 60 MW.
  - 2026: CTRL −2241 (t −1.7), MJ +4626 (t +1.8, but only +579 without the best 5 days).
  - **July hold-out: +594 (t +0.4), −2100 without the best 5 days. 06-22..06-30 gave +2497; July proper gave −477.**
- **Per-hour signal.** This is the correlation of the solar adjustment with the residual (spread − Ŝ_live) over hours 06–18, with the hit rate when the adjustment flips the side:

| window | corr | flip hit |
|---|---|---|
| CTRL26 | −0.22 | 0.45 |
| MJ26 | +0.05 | 0.66 |
| JUL26 | +0.17 | 0.57 |
| MJ25 | +0.07 | 0.36 |
| CT25 | −0.06 | 0.31 |

- **Conclusion.** The sign flips window to window, and the tail drives the result. The MJ26 gain does not carry into July. Our actual July solar hours earned +11.5k/d with solar off. It fails Tier A (t_hist 1.21 < 2) and Tier B (z 1.28 / 0.71, with a catastrophic CTRL26). The May–June solar-hour loss looks transient, so keep solar off.

## 4. Best fix candidate and the evidence it still needs

**F20.**
- Here: history +69 €/d (t 1.50), 2026 live re-clear +144 (t 0.5), July +7, 2025 @60 +210 (t 2.2). It is positive in every window with no catastrophic sub-window.
- Separately, research/sf_conf_size gives t_hist 2.12.
- It fails Tier B on real 60 MW live (z 1.43). It formally reaches z 2.63 only with the 2025 counterfactual at 60 MW, which was not live at 60 MW. Without the best 5 days it is about 0, so it is a tail effect worth roughly +100–200 €/d.
- Needed: about 60 more clean forward-shadow days (sf_shadow already runs it). It passes if the live t reaches about 1.3, so that z ≥ 2 with t_hist 1.5.
- If it passes, the minimal diff is in bot/strategy_v2rs.py: in `ladder`, when `abs(s_hat) >= 20`, return `_tranches(s_hat, d_hat, min(cap_mw, abs(s_hat)/(2*K_REAL)), n, lo, hi, OFF)` (the full book at +OFF). This diff is **not applied**.

**Leaders' short tilt.** The gap is a regime effect from the leaders' persistent short bias. It needs its own pre-registered study (history plus regime evidence) and is not a knob flip. research/sf_r8_dd is pre-registering a day-direction tilt.

**Ops first.** Stop the second writer. Until then, July and later live numbers measure someone else's book.

## Files

| file | what it does |
|---|---|
| decomp.py | gap decomposition |
| gap.py | daily gap |
| cf.py | counterfactual engine, 2025 + 2026 |
| cf_oos.py | out-of-sample windows, by a sibling agent |
| fetch25.py, fetchjul.py | GET-only, polite cache fills |
| table.py | variant table |
| hist.py, histtab.py | history check |
| tiers.py | tier statistics |

Data lives in data/sf_mayjun/, which is gitignored.
