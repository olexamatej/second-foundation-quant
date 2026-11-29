# sf_crowd_fade: should the crowd fade (Ŝ_eff = Ŝ − K·net_hat) go live? VERDICT: NO. It fails Tier L and loses on the fresh block

Research only. Nothing in `bot/` was edited. No sf-* unit was touched and no orders were sent. Every API call was a GET: the curves and the round-data/feeds cache extension.

The spec is frozen from `research/sf_r4_br/cands.py`: ridge λ 1, intercept, features Ŝ, net(D−1 same hour), daymean net(D−1) and recent_y12, PROXY q = clip(Ŝ/2K0, ±60). No new grid.
- **Three candidates, all named before scoring:**
  - **c1**: net~Ŝ+lag, K 0.029. This is sf_r4_br #1.
  - **c1h**: the same model with K 0.0145.
  - **c3**: net~lag only, K 0.029. This is sf_r4_br #3.
- **Two controls, which are not candidates:**
  - **tilt**: Ŝ + the block mean of −K·net_hat. A constant long tilt matched in size.
  - **shape**: the candidate with its block-mean shift removed.

## Data (task 1)
- **Curves.** sf_r4_cr and orders_decode fetch them with `GET /api/game/day-ahead-curves` through the kit `GameClient.get_day_ahead_curves`. The script is `research/orders_decode/fetch.py`, which writes `data/orders_decode/curves/curves_<D>.json`.
  - 01-28..04-25 were already on disk, from an uncommitted fetch in `research/sf_r5_nh`.
  - `fetch_curves.py` added 04-26..05-01. It is the same call, without the dashboard day list, because the VM is down. 05-02 was not yet released.
- **Gate legality, checked live.** With round D = 05-02 open, the curve for 05-01 (D−1) was available and the curve for D was not. So net(D−1) is known at the D gate. The D−1 hours 00–11 had also been realised, so ry12 is known too.
- **Ŝ.** `recompute.py` is the sf_r5_nh/sf_r3_sh walk-forward with the current live config and `/tmp/sfrefit` round data. Where `data/live_forecasts` stops (after 04-23), it falls back to `/tmp/sfrefit2/feeds_D` filtered to the gate.
  - The rebuilt v2r equals the logged live v2r exactly (max |Δ| 0.00) on every day to 04-28.
  - From 04-29 the live log diverges (median 4–13 €). The game now runs a round every 30 s and the live book races ahead (live log is at 05-06+).
  - **So the window is frozen at delivery day 04-28.**
- **Team net.** `build_net.py` (the sf_r4_cr decoder) covers 345 curve days, 05-16..05-01. Net is known on 100 % of fresh-block hours.
- **Blocks:**
  - A = 07-31..10-31 (93 d).
  - B = 11-01..01-27 (88 d).
  - **F = 01-28..04-28 (91 d).** The spec was frozen before these days existed.

## Results
The proxy reproduces sf_r4_br exactly: c1 A→B +2839/d t 0.84, B→A +4335/d t 1.92.

**Paired daily Δ vs base, €/day (t, ex-top-5 sum).** A is scored with the B-fit, B with the A-fit, and F with the A∪B fit.

| | half A (B→A) | half B (A→B) | **fresh F (AB→F)** | Tier L |
|---|---|---|---|---|
| **proxy c1** | +4335 (1.92, +154k) | +2839 (0.84, +164k) | **−3821 (−1.05, +167k)** | FAIL |
| proxy c1h | +1278 (1.62, +58k) | +765 (0.67, +54k) | **−868 (−0.63, −34k)** | FAIL |
| proxy c3 | +3169 (1.69, −6k) | +1551 (0.56, −63k) | **−2942 (−0.98, −8k)** | FAIL |
| re-clear c1 | n/a (no D̂ store) | +1812 (0.66, +106k) ¹ | **−2074 (−0.80, −203k)** | FAIL |
| re-clear c1h | n/a | +807 (0.77, +18k) ¹ | **−308 (−0.30, −54k)** | FAIL |
| re-clear c3 | n/a | +2207 (0.86, +11k) ¹ | **−1162 (−0.50, −157k)** | FAIL |

¹ The re-clear B covers 11-09..01-27 (80 d). The live D̂ store has a gap from 08-14 to 11-08 (VM era), so A cannot be re-cleared.

- F c1 has ex5 > 0 even though its mean is negative. Its five largest-|Δ| days are losses, mostly in April.
- **F by month** (proxy c1 / re-clear c1, €/d):
  - Jan (4 d): −3986 / −3408.
  - Feb: −2465 / −2045.
  - Mar: +2666 / +3656.
  - Apr: −12335 / −8256.
- **Expanding monthly walk-forward** (refit on all prior 60 MW days, scored 09-01..04-28), proxy c1:
  - first half +3586 (1.50);
  - second half −2032 (−0.56).
  - Same pattern: it works on the old window and fails on the new one.
- **The -nonight proxy** (00–05 dropped, as live) changes nothing. F: c1 −3020 (−0.90), c1h −288, c3 −2366.

**(b) Re-clear details.** `reclear.py` and `score_reclear.py` use the `research/shadow_eval/evaluate.py` functions unchanged.
- Live book: v2rs-kguard-nosolar-thermal-nuc-h13, with +20/+10 (WEAK_S 13), hours 00–05 dropped, 60 MW / 10 orders.
- For every live day, our live tranches are removed from the stored curve and each arm is re-cleared. Realised' = realised + Kr·own − Kr·net_cf.
- Reproduction:
  - The limits match live to p99 0.01 € (max 5 €, a few H13 boundary hours).
  - **Base on F = +3884 €/d, against +3862 €/d logged live on the same hours.**
- Realised-side Kr 0.0087 / 0.0195 / 0.028 moves c1 F from −1964 to −2161. The sign never changes.
- Sensitivity: with ref from the D̂ store + bias instead of the live limits (the store drifts 1–3 € in Dec, Mar and Apr), F reads c1 −600 (−0.27), c1h −183, c3 −631. Still negative.

**Task 3, long-intercept check.**
- On the old halves the gain was *not* a tilt. The matched tilt earned only +176/+270 €/d, and c1 − tilt on B→A was +4066 (t 2.14).
- On F the c1 shift is large and long: mean −K·net_hat = +6.7 €/MWh, because the crowd sat short at about −300 MW.
- Both the tilt (−1656, t −0.75) and the shape part (−830, −0.45) lose. c1 − tilt is −2165 (−1.10).
- Re-clear F: tilt −413, c1 − tilt −1661 (−1.07).

**Why it fails on F** (`diag.py`, hour level, "spread ~ Ŝ + x"):

| block | sd net | mean net | corr(net, Ŝ) | K on realised net (t) | K on gate net_hat (t) |
|---|---|---|---|---|---|
| A | 467 | −71 | 0.77 | +0.003 (0.7) | −0.016 (−1.2) |
| B | 502 | −22 | 0.76 | +0.003 (0.9) | −0.044 (−3.7) |
| F | 473 | −306 | 0.77 | −0.018 (−4.4) | **−0.004 (−0.3)** |

- The crowd is as large and as Ŝ-aligned as before. net_hat predicts it well: OOS R² 0.62 on F.
- But the gate-predictable part no longer loads on the spread. By month the loading given Ŝ is −0.09, +0.02, −0.00, −0.01, +0.02, −0.21, +0.03, −0.05, **+0.09 (Apr)**. It is not a stable parameter.
- Ŝ's own edge partly came back on F: hit rate 0.527, base proxy +5.6k/d, re-clear base +3.9k/d.
- Fading a predicted crowd that does not tax the price just moves the book long, against our own signal.

## Verdict and the best fix candidate
- **Tier L: FAIL for all three.** No half reaches t ≥ 2, and the fresh block, which is the key evidence, is negative for every candidate on both proxy and re-clear. **No bot patch is proposed.**
- **Variants counted:** 3 candidates, 2 controls, 0 tuning grids.
- **Best fix candidate: c1h (K 0.0145).** It loses least on F (re-clear −308/d, t −0.30) and was positive in both old halves. It still is not a fix: F has the wrong sign.
  - Its daily Δ sd is about 7.6k against an effect under 1k/d. Reaching t 2 even at the old effect size would take about 360 live days.
  - It would also need the monthly "K on net_hat given Ŝ" row of `diag.py` to turn stably negative again. Reopen this line only if that metric is < 0 with t ≤ −2 for two consecutive months.
- **What a live version would need**, if it ever passes:
  - The gate-time D−1 curve (`GET /api/game/day-ahead-curves`, delivery D−1). It is available at the D gate.
  - **The bot does not fetch it today**: `bot/` has no `get_day_ahead_curves` call.
  - The orders_decode decoder (`decode.extract_day`, cap-aware) moved into `bot/`.
  - The frozen ridge coefficients. ry12 is already in the bot's spreads frame.
  - The hook would be a ladder wrapper like `bot/strategy_v2rs_crowd.py`: `v2rs.ladder(s_hat − K·net_hat, …)`.
- **Keep the live book as is.** Its re-clear on F matches the live log (+3.9k/d).

## Files
- `fetch_curves.py`: GET-only curve fetch.
- `recompute.py`: Ŝ rebuild.
- `build_net.py`: decoded team net.
- `frame.py`: the frozen spec.
- `proxy.py`: (a) and (c), with the controls. Output in `out/proxy.txt`.
- `diag.py`: `out/diag.txt`.
- `reclear.py` (`SF_FADE_REF=implied|store`) and `score_reclear.py`: output in `out/reclear.txt`.
- `out/` is git-ignored and rebuilds in about 1 min.
