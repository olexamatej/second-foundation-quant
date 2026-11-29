# sf_r5_nh: crowd-tax candidate Ŝ_eff = Ŝ − c·net_hat, re-cleared against live H13 on live curves

Research only. Nothing deployed, no orders, no sf-* service touched, read-only GETs.

## PRE-REGISTRATION (written before any result was computed)

**Baseline** = the live strategy: v2rs H13 ladder (WEAK_S 13, WEAK_OFF 10, OFF 20, FRAC 0.5, 60 MW, 10 orders), night 00–05 UTC dropped,
built from the recomputed traded Ŝ (`recompute.py`, identical code path to `research/sf_r3_sh/recompute.py`).
**Candidate** = same ladder built from Ŝ_eff = Ŝ − c·net_hat, net_hat = ridge(net ~ 1, Ŝ, net(D−1, same hour), daymean net(D−1), recent_y12)
fitted on the training fold only. c = 0.029 is the primary; c ∈ {0.02, 0.04} are sensitivity only.
Both books are re-cleared hour by hour on the released curve with our logged orders stripped (`bot/_v2_backtest.clear_book`,
same clearing as `bot/impact`). Realised' = realised − K_self·(net_alt − net_actual) for K_self ∈ {0.0087, 0.02, 0.028}.

**Folds.** F1: fit 07-31..10-31, test 11-01..latest. F2: fit 11-01..latest, test 07-31..10-31. F3 (time-ordered): fit 07-31..12-31, test 01-01..latest.

**Decision rule (result → action):**
1. **Tier L PASS** (live-only evidence) needs, for c = 0.029, on BOTH held-out halves F1 and F2: paired daily Δ t ≥ 2, Δ > 0, ex-top-5 > 0 (top-5 = five best Δ days removed), at ALL three K_self; AND F3 Δ > 0 with ex-top-5 > 0; AND the candidate beats the constant-long-intercept control (same train-fold mean shift) on F1 and F2 (Δ_cand − Δ_ctl > 0 in both).
2. **AGENTS.md ship gate** additionally needs t ≥ 2.5 on fresh live data against live, history Δ not negative, wins at all three K, survives top-5, months +/− reported. History has no team curves, so the history condition cannot be tested for this candidate; it can at best reach "Tier L PASS — not shippable under AGENTS gate without a history sign check". → Action: report, do NOT deploy in any case (task instruction).
3. If the candidate does not beat the long-intercept control → KILL as "a long bias, not crowd information", regardless of t.
4. If a fixed-proportion shrink (1−α)Ŝ with train-fold α captures ≥ 80 % of the candidate's Δ on both halves → label it "a rescale": the implication is sizing (q = |Ŝ|/2K saturates), not a direction change.
5. Otherwise (consistent sign, t < 2) → "lead, FAIL Tier L on t", list what extra data would decide it.

Results below this line were written after running.

## Verdict (by the pre-registered rule): KILL the crowd-tax candidate as a 60 MW change. Rule 3 also applies: it does not beat the constant-long control.

Re-cleared against the live H13 book on the live curves, Ŝ_eff = Ŝ − 0.029·net_hat is **about zero**. Its F1 and F2 t values are −0.01 and +0.56, far below 2. Ex-top-5 is negative in every fold. br's +2.8k/+4.3k proxy came from the window that ended 01-27. On the 81 new days (01-28..04-25) it loses: proxy −3.4k/d, re-clear −1.85k/d. The mechanism itself still holds on the new data (point 4 below). The candidate built on it does not make money.

## Data (task 1)
- Fetched with read-only GETs at 0.2–0.3 s pacing: curves 2026-01-28..04-25 (`fetch.log`, `research/sf60_lead/fetch_curves.py`); round data to 04-25 (`fetch_rd.py`, saved in `/tmp/sfrefit_nh`); forecasts and notices to 04-23 (`research/sf_r2_fc/fetch_fc.py`). One 429 on the 04-24 forecasts, so 04-24/25 have no feeds.
- The traded Ŝ was recomputed with `recompute.py` (a byte copy of `sf_r3_sh/recompute.py`) through 04-25. It **matches `data/shat_full.parquet` exactly** on the 9912 overlapping hours (max abs diff 0).
- Decoded team net comes from `build_net.py` (a copy of `sf_r4_cr/build.py`), 2025-05-16..2026-04-25.
- Re-clear coverage: **252 days, 4466 hours, 07-31..04-25.** Hours 06–23 UTC only, because the live strategy drops hours 00–05. Each hour needs a full 10-order logged book. Rebuild check (`prep.py`): rebuilding H13 from (recomputed Ŝ, inferred anchor d̂) reproduces the logged book to < 0.02 € in **91.6 %** of hours. Most misses are the lag1-off episode, where live Ŝ differed. Results restricted to the exact-rebuild hours are given in `out_eval.txt` and agree with the full set.
- Baseline H13 re-cleared: **+3.47k/d** at K_self 0.02, and the same ±25 €/d at 0.0087 and 0.028.

## Re-clear results (task 2): paired daily Δ vs live H13, test fold only (`evalc.py` → `out_eval.txt`)
Shown at K_self = 0.02. All three K_self values are in `out_eval.txt`; they differ by < 150 €/d and never change a sign.

| variant | F1 test 11-01..04-25 (161 d) | F2 test 07-31..10-31 (91 d) | F3 time-ordered 01-01..04-25 (108 d) |
|---|---|---|---|
| **cand net~Ŝ+lag, c 0.029** | −12/d, t −0.01, ex5 −387k, mo +4/−2 | +969/d, t +0.56, ex5 −133k, mo +3/−1 | −224/d, t −0.09, ex5 −404k, mo +2/−2 |
| c 0.02 | +646, t 0.56, ex5 −152k | +958, t 0.91, ex5 −53k | +702, t 0.46, ex5 −163k |
| c 0.04 | −874, t −0.30 | +1413, t 0.50 | −1289, t −0.33 |
| net~Ŝ only (shrink + intercept) | +164, t 0.13 | +1529, t 0.80 | −242, t −0.15 |
| net~lag only (crowd persistence) | +801, t 0.46, ex5 −270k | +1032, t 0.78, ex5 −75k | +1493, t 0.58, ex5 −239k |
| CTL constant long shift (train mean) | +245, t 1.09, ex5 −8k, mo +5/−1 | +465, t 0.51 | −51, t −0.68 |
| SHRINK (1−α)Ŝ, α = 0.029·b1 ≈ 0.53 | +41, t 0.08 | −180, t −0.23 | +56, t 0.09 |

- **Tier L:** FAIL. Both halves have t < 2 and every ex5 is negative. **AGENTS gate:** FAIL (t ≥ 2.5 not met; history cannot be tested because history has no team curves).
- F1 split: the 11-01..01-27 window (br's) gives re-clear **+1.85k/d, t 0.72**. The new 01-28..04-25 window gives **−1.85k/d, t −0.66**, with months Jan −16k, Feb −48k, Mar +121k, Apr −207k (`out_split.txt`).
- The lag-only variant is positive in all three folds but nowhere near t 1, and its ex5 is negative. It is a tail bet, not a lead.

## Long-bet check (task 3, c 0.029, K_self 0.02)
| fold | flipped hours (share) | flip→long | same-sign (H13 threshold / fill) | cand vs CTL |
|---|---|---|---|---|
| F1 | 0.19: −96k | 0.18 of hours: −106k | +94k | cand −2k vs CTL +39k → **loses to CTL** |
| F2 | 0.16: +85k | 0.16: +88k | +4k | cand +88k vs CTL +42k → beats |
| F3 | 0.20: −96k | 0.20: −103k | +72k | cand −24k vs CTL −6k → **loses to CTL** |

- Almost all flips go short→long (flip→short is ≤ 1 % of hours).
- The whole Δ is the flipped long hours, and their sign changes with the fold. The candidate is a long bet in small-|Ŝ| hours.
- It does not beat the dumb constant-long control in 2 of 3 folds, so rule 3 → KILL.

## Rescale question (task 4)
- **The live book is a sign-only book.** q = min(60, |Ŝ|/2K) is already at full size when |Ŝ| ≥ 2.34 €. That covers 92 % of hours, and 48 % of hours are in the H13 weak zone.
- So the ~0.53 proportional shrink does almost nothing: +41 / −180 / +56 €/d, through the H13 threshold and a few sub-cap hours. Ŝ_eff's effect on the live book comes **only from sign flips** plus H13-zone moves, not from rescaling.
- The sizing implication: shrinking Ŝ cannot express "the crowd eats 55 %" at 60 MW. Only fewer MW would, and size changes are on the FAILED list.
- br's proxy (q = clip(Ŝ/2K0, ±60)) saturates the same way, so the proxy-vs-re-clear gap is not about size. The gap is the data window plus fill and price effects; the re-clear is about half the proxy's magnitude in both directions.

## Mechanism at 180 MW (asked; PROXY, not a re-clear: no 180 MW curves exist)
- At 60 MW on the extended data: crowd net sd **453 MW** (60a) and **514 MW** (60b), slope 18.5–18.9 MW per € of Ŝ, corr 0.76–0.77, **tax share K·c1 = 0.54–0.55**.
- On the new 01-28..04-25 data, corr(Ŝ, spread) is +0.07 against corr(Ŝ, spread + 0.029·net) of +0.24. The crowd term is still there, out of sample for br.
- If the crowd net scales 3× at 180 MW (it went ×3.1 from 20 to 60 MW) and K stays 0.029: crowd sd ≈ **1.4–1.5 GW**, tax share ≈ **1.6**. The crowd would then **over-shoot** the consensus. In the proxy, corr(Ŝ, spread_180) = **−0.24..−0.27** and the live sign-following book loses **−43..−51k/d**. Ŝ − 3·0.029·net_hat flips 64–73 % of hours and gains +87..+121k/d (t 4.5–6.7) in the proxy (`out_proxy180.txt`). At 2× scaling it is still corr ≈ −0.10 and baseline −16..−19k/d.
- **This proxy is nearly circular.** It writes the assumed K·net into the target and then subtracts a fitted net_hat. It shows what the mechanism *implies* and is not evidence. The open questions are:
  1. whether teams use the full 180 MW (they did at 60);
  2. whether K is linear at 3× volume. The realised-price part (~0.022) is unfilled MW settled as imbalance, so it is plausibly linear;
  3. whether teams adapt.
- **This is the largest risk to the score: ~75–80 % of the remaining score is at 180 MW, and the mechanism predicts the live Ŝ-sign book turns negative there.** The decision has to be made on the first 180 MW days, not on 60 MW data. Recommended pre-registered check: on the first N ≈ 10 settled 180 MW days, decode the crowd net and re-fit K. If sd(net) > 1 GW and K·c1 > 1, the consensus sign is over-taxed, and the c·m·net_hat flip family needs a live re-clear on those curves. Not a decision for this report.

## How it would sit in the bot (not deployed; KILL at 60 MW)
Gate legality: every input is known at D−1 12:00. **Latency is verified:** while round D = 04-26 was open (as_of 04-25 12:00), `GET /api/game/day-ahead-curves` already returned the 04-25 (D−1) curves, 7 s after the round opened (`latency_probe.py`).
- The risk is the 30 s round window. The curve must be fetched and decoded inside it; decoding a day takes about 0.15 s.
- The fallback is net_hat from Ŝ only, the F3 coefficients −111.7 + 18.0·Ŝ.
- It is also an extra GET per round on a rate-limited API: one 429 was seen in this run.
```python
# bot/strategy_v2rb.py, after s_final (= s_v2r + drift + thermal) is formed for the 24 products of day D
CROWD_C = 0.0          # 0 = off; candidate value 0.029
B = (-100.51, 15.67, 0.13, 0.10, 1.44)   # F3 fit (07-31..12-31): 1, Ŝ, net(D−1,h), daymean net(D−1), recent_y12
def crowd_adjust(s_final: np.ndarray, net_prev: np.ndarray | None, ry12: float) -> np.ndarray:
    """net_prev: decoded all-team net per hour of D−1 (research/orders_decode/decode.extract_day on the D−1 curve
    from client.get_day_ahead_curves(delivery_from=D−1, delivery_to=D)); ry12 = mean spread D−1 00..11 UTC."""
    if CROWD_C == 0.0:
        return s_final
    if net_prev is None or not np.isfinite(ry12):          # curve not released / decode failed -> Ŝ-only fallback
        nh = -111.68 + 18.03 * s_final
    else:
        nh = B[0] + B[1] * s_final + B[2] * net_prev + B[3] * net_prev.mean() + B[4] * ry12
    return s_final - CROWD_C * nh
```

## Files
`fetch_rd.py`, `latency_probe.py` (GET only), `recompute.py`, `build_net.py`, `prep.py` (base curves, anchor, rebuild check), `evalc.py` (re-clear, folds, controls, decomposition), `proxy180.py`, and `out_*.txt`. `out/` is git-ignored.
