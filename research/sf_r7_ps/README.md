# sf_r7_ps: what the top teams did around the 20→60 MW switch (2025-07-31), and a plan for the first 180 MW hours

This was read-only. I made no API calls, sent no orders and touched no sf-* service. The inputs were `/tmp/sfm/teams.json` (published daily PnL), `/tmp/sfm/r_*.json` (hourly DA/spread), `research/sf_re_re4/out/q.parquet` (decoded team positions per hour) and `research/sf_r4_cr/out/hours.parquet` (decoded crowd net and our logged position).
- Scripts: `a.py` (published PnL, lead share, stance beta), `b.py` (decoded stance, gate-feature regression, crowd), `c.py` (lead decomposition, simple day rules).
- Outputs: `out_a/b/c.txt`.
- **All evidence is live-only and comes from n = 1 switch.**

## TL;DR
1. **Everyone flipped at the switch, including us, and the market drove it.** In the pre-week (07-24..30), decoded net stance was −0.54..−0.67 of cap for the leaders and −0.46 for us. In week 1 it was +0.22..+0.51 for the leaders and +0.22 for us. Week 1 PnL was us 151k against leaders 94–169k, so **we were not behind in week 1**.
2. **The lead was built in weeks 2–5 (08-07..08-31), not at the switch.** The first month gives 42–95 % of each top-5 team's total lead over us (aLLMonds 356k of 680k, gex 307k of 725k), and week 1 gives about 0: +18k, −58k, −25k, +9k, −55k.
3. In weeks 2–5 the decoded (leader − us) PnL splits into a day-level net-stance part and a within-day allocation part:
   - aLLMonds: +125k day-level, +66k within-day.
   - gex: +124k / +198k.
   - nahé: +11k / +179k.
   - **Over half is hourly allocation on a few trend days, not "being long"**, which matches leaders60 §2.
4. **The stance is predictable, and it is not a constant bias.** Pooled leader stance follows m010 (D−1 00–10 mean spread, t 10), r7 (D−7..D−2 mean, t 3.0) and D−1 DA level (t 2.4). Own D−2 PnL is not significant (t −1.4). In the first 4 weeks the constant is −0.13 (t −1.0) with R² 0.41, so there was **no extra long bias in the first month**. A +0.2..+0.5 long tilt appears only after September (gex +0.49).
5. **The market did it, not the crowd.** In the first month the mean daily spread was +10.8 (t 1.6), and weeks 1–2 were +13.4 and +23.3. The decoded crowd net was about 0 (−13 / +34 MW/h, against −172 at 20 MW), and corr(day crowd net, day spread) was +0.10. So teams did not all go long together, and there was no price response; this is consistent with sf_r4_cr, which found K ≈ 0.
6. **"Follow the recent-spread sign" would have lost at the switch.** On 07-31 r7 was −16.5, and it stayed negative until 08-05 while spreads were mostly positive. The sign(r7) day rule made −322 €/MW/d in week 1. Always-long made +322 in week 1 and +440 (t 1.9) over 2 weeks, but it made −164 (t −2.5) over the preceding 197 days, so that is hindsight.
7. **Plan for 180 MW: do not add a switch overlay.** Keep A+H13 and pre-register the monitoring and decision rule below. No historical analogue exists; the only evidence is one live switch.

## 1. Published PnL by block (k€) and lead over us
| block | aLLMonds | gex | Els | fritez. opice | 2Good | **us** | full_buy@cap | days |
|---|---|---|---|---|---|---|---|---|
| 20 MW 01-01..07-23 | 873 | 714 | 816 | 598 | 694 | 873 | −368 | 204 |
| pre-week 07-24..07-30 | 0 | 38 | 18 | 12 | 9 | 28 | −64 | 7 |
| **wk1 07-31..08-06** | 169 | 94 | 127 | 161 | 97 | **152** | +135 | 7 |
| wk2 08-07..08-13 | −14 | 171 | 21 | 43 | 45 | 18 | +234 | 7 |
| wk3–4 08-14..08-31 | 293 | 135 | 192 | 171 | 39 | **−77** | +130 | 18 |
| 60 MW rest 09-01..10-29 | 219 | 312 | 34 | 49 | 125 | −139 | +137 | 60 |

| lead over us (k€) | total 01-01..10-29 | first month 07-31..08-31 | wk1 | first-month share |
|---|---|---|---|---|
| aLLMonds | 680 | 356 | +18 | 0.52 |
| gex | 725 | 307 | −58 | 0.42 |
| Els | 412 | 248 | −25 | 0.60 |
| fritez. opice | 295 | 282 | +9 | 0.95 |
| 2Good | 155 | 89 | −55 | 0.57 |

How fast they reverted: there was no reversal at a fixed horizon. The stance tracks the market week by week.
- The PnL-on-full_buy beta, which approximates the day-level long share, was −0.7 in late June, −0.5..−0.9 in the pre-week, +0.2..+0.7 in August, about 0..+0.2 in September and +0.4 in October (`out_a.txt` 1c).
- Ours had the same sign in every block except late August, where it was −0.04, and September, where it was −0.46. That September divergence is where we fell behind again.

## 2. Decoded daily stance (mean q/cap) by block (decoded days / n)
| block | aLLMonds | gex | nahé | Gaians | us | crowd net MW/h | mean spread |
|---|---|---|---|---|---|---|---|
| 07-10..07-23 | +0.25/14 | +0.22/13 | +0.24/13 | −0.04/14 | +0.01/14 | −58 | +6.7 |
| 07-24..07-30 | −0.64/7 | −0.67/7 | −0.65/7 | −0.65/7 | −0.46/7 | −241 | −19.0 |
| 07-31..08-06 | +0.51/6 | +0.22/7 | 0.00/5 | +0.58/3 | +0.22/7 | −13 | +13.4 |
| 08-07..08-13 | +0.50/4 | +0.21/5 | −0.12/5 | −0.29/2 | +0.34/7 | +34 | +23.3 |
| 08-14..08-31 | +0.07/11 | +0.38/14 | −0.05/16 | +0.22/7 | +0.20/18 | −56 | +5.0 |
| 09-01..10-15 | +0.20/26 | +0.44/34 | +0.06/40 | −0.35/15 | +0.01/42 | −101 | −0.7 |

Els, fritez. opice and 2Good have no or very few clean decoded 60 MW days (the decoding is biased toward clean full-position days), so for them only the published-PnL view in section 1 is available.

## 3. Is the stance predictable at the gate?
The regression is f = mean q/cap per team-day on z-scored gate features, with day-clustered t. The sample is aLLMonds, gex, nahé and Gaians, 05-16..10-15.

| sample | m010 (D−1 00–10) | r7 (D−7..D−2) | D−1 DA level | own D−2 PnL | const | R² | n |
|---|---|---|---|---|---|---|---|
| 20 MW | **+0.41 (9.3)** | +0.08 (1.6) | +0.10 (1.8) | −0.08 (−1.7) | −0.17 (−3.6) | 0.48 | 373 |
| 60 MW all | **+0.28 (4.9)** | +0.17 (2.7) | +0.06 (1.1) | −0.02 (−0.3) | +0.02 (0.4) | 0.26 | 200 |
| 60 MW first 4 weeks | **+0.33 (4.9)** | +0.05 (0.5) | +0.16 (2.1) | −0.09 (−1.1) | −0.13 (−1.0) | 0.41 | 73 |
| pooled, with dummies | +0.38 (10.4) | +0.12 (3.0) | +0.09 (2.4) | −0.05 (−1.4) | post +0.28 (3.0), first4w −0.26 (−2.1) | 0.45 | 573 |

- The constant moved from about −0.17 (a short bias at 20 MW) to about 0 at 60 MW. **In the first 4 weeks the stance needs no extra long constant**: post + first4w ≈ +0.03.
- The "step change" re4 saw is mostly m010/DA flipping sign together with the market. A level shift of the intercept (short bias → neutral → later long) is also present, but it is not a switch-day jump.
- Own-PnL feedback is absent (t −1.4..−0.3), so they did not chase their own wins.
- In the 60 MW data, at most 26–41 % of the stance is explained, so the remainder is information we don't have or judgement (re4).

## 4. Day-level vs within-day split of (leader − us) PnL on decoded days (frictionless, k€)
| block | aLLMonds tot / day / within | gex | nahé |
|---|---|---|---|
| pre-week | −28 / −17 / −11 | +10 / −7 / +16 | −10 / −13 / +3 |
| wk1 | +32 / +20 / +12 | −58 / −43 / −16 | −33 / −51 / +18 |
| **wk2–5** | **+191 / +125 / +66** | **+322 / +124 / +198** | **+190 / +11 / +179** |
| 09-01..10-15 | +99 / +9 / +90 | −20 / −59 / +38 | −54 / −2 / −52 |

## 5. Simple day-level gate rules (±cap all day, €/MW-cap/day, t), live-only
| window | always long | sign(m010) | sign(r7) | −sign(DA vs 28 d median) |
|---|---|---|---|---|
| 20 MW 01-15..07-30 (197 d) | −164 (−2.5) | +102 (1.6) | +17 (0.3) | −116 (−1.7) |
| first 3 days | +306 | −523 | −306 | +45 |
| first 7 days | +322 (1.3) | −33 | **−322 (−1.3)** | −172 |
| first 14 days | +440 (1.9) | −8 | +118 | +35 |
| first 32 days | +260 (1.6) | +89 | −49 | +33 |
| 09-01..10-15 | −17 | +123 (1.2) | +198 (1.9) | 0 |

None of these rules is significant over the whole 60 MW phase. All have |t| ≤ 1.2 over 76 days. On history, the m010 copy already FAILED (−1.8M), and Ŝ + κ·m010 reached t 1.36 at most (re4).

## 6. Answers
- **Did they switch stance at the phase change?** Yes, from about −0.65 to about +0.2..+0.5 of cap. But **so did we** (−0.46 → +0.22), and the move follows m010, D−1 DA and the market sign. It was not a manual bet and not a constant bias.
- **Share of the lead from this window:** 42–95 % of each top-5 team's lead comes from 07-31..08-31, and about 0 of it from week 1. It came in weeks 2–5. More than half of it (gex 62 %, nahé 94 %, aLLMonds 35 %) was within-day allocation on trend days, the rest day-level stance.
- **Reversion:** there was no fixed-horizon reversion. The stance tracks the weekly market sign, and their October long tilt (+0.4) is a later, separate shift.
- **Market or crowd?** The market. Spreads were really positive in the first 2 weeks, while the crowd was net flat. There was no herd and no measurable price response.

## 7. Pre-registered plan for the first 180 MW hours (NOT deployed; this is a decision rule for the coordinator)
**Pre-registration, from 03:00 UTC through game day +14 at 180 MW:**
1. **No switch overlay.** No always-long, no follow-r7 and no m010 tilt. Keep A+H13 as is.
   - Analogue evidence: in week 1 of the one past switch, we matched the leaders on the same book.
   - The obvious "follow recent spread" rule lost −322 €/MW/d in that week, because the pre-switch spread regime does not carry over across a switch.
   - Always-long won after the switch but was −164 (t −2.5) before it, so choosing it now would be picking the n = 1 outcome.
2. **Monitor, but do not act on it, each game day for the first 14 days.**
   - Our day-level beta to full_buy against the published leader betas.
   - Decoded crowd net (sf_r4_cr method), and corr(our day stance, sign m010).
   - Within-day vs day-level split of the gap against aLLMonds/gex (c.py §4) once curves are released.
3. **Decision trigger to escalate to the user (not auto-deploy):** escalate if after 7 game days at 180 MW the gap to the leaders' average is < −2σ of the 60 MW wk1 spread of team results, and > 50 % of it is day-level stance (c.py split).
   - In that case the only candidate with any history support is Ŝ + 0.10·m010 (re4: hist t 1.36, live flat). It would be Tier B at best and currently does not pass.
   - If the gap is mostly within-day, the fix is in Ŝ on trend days (leaders60 §3), not stance.
4. **Expect more day-level variance.** After the 60 MW switch the day-mean spread-residual sd rose from 6.8 to 12.5 (sf_r4_br). Plan for bigger trend days and a larger tail in the first weeks. That argues against adding any directional size.

Honesty: there is n = 1 switch, about 5–7 decoded days per team in week 1 and 32 days in the first month. Every number here is live-only, and none reaches t ≥ 2 for a rule.
