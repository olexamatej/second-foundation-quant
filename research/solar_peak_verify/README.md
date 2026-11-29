# solar_peak_verify: lead180_reverse C2 (solar_adapt) as an overlay on the current live book

No game API writes, no SSH, nothing under bot/ changed. Data:
- VM `rounds/r3/analysis` for 2027-04-01 onward, fetched 2026-11-29 (cached in `data/solar_peak_verify/`, which git
  ignores). It has full settled days up to **2027-05-03**; 05-04 is partial.
- The mid180_size panel for everything earlier (2023-01..2027-03-31).

The 180 MW window is 2026-11-23..2027-05-03, 162 full days. The current live config (jump40 + njump20) was active on
13 of them, 2027-04-21..05-03.

## Verdict: FAIL (Tier B not met by the pre-registered primary). No patch written.

## Pre-registration (fixed before any result was seen)

**Primary:**
- Overlay: dq_h = 10 MW per GW of solar shape × sign(mean of XS over D-L-1..D-2), with L = 28 and lag 2.
- Netting: the overlay is added to the live book at every hour the book trades, including the 00-05 jump-only night
  book. BUY_OFF 10-13 is applied after netting, and the cap is ±180 MW.
- Scored at K = 0.02.

**Secondary:** cs 5/10/15 × L 14/28/56; K 0.0087/0.028; stress K×1.7 (0.034) and K×2.5 (0.05); a midday-decay δ of
5 or 10 EUR.

**Gate-legality and lookahead check:**
- SS uses the gate brief's provider forecasts for day D only.
- XS rows end at D-2.
- Leak check: if the window is allowed to include D itself (lag 0), pre-r3 t jumps from 0.16 to 4.75. At lag 2 there
  is no such jump, so the scoring does not leak the same-day outcome.

**Live book model (`score.py`).** This is bot/strategy.py at e2fc631:
- Hours 06-23: clip(Ŝ-leg β0.025 + 2·shape14 + 40·z·w(h)), then no buys 10-13.
- Hours 00-05: 20·z.
- The 60 MW era is re-scored at cap 180.
- The PnL proxy is the linear one from mid180_size, Σ Q·(y + K·n_act − K·Q), shown as the increment over live.

## Results (EUR/day increment over the live book; r3 = 162 days to 2027-05-03)

| config | K | r3 (t) | ex-top-5 | worst | r3 halves t | months + | r2 2025 / 2026 t | 23-24 t | pre-r3 t | z | live-cfg 13 d |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **PRIMARY cs10 L28** | 0.02 | **+3653 (2.09)** | +1722 | −58.6k | 2.62 / 1.08 | 5/7 | −0.03 / −0.44 | 0.24 | 0.16 | **1.59** | **−3.5k** |
| PRIMARY | 0.0087 | +4284 (2.45) | +2343 | −57.7k | 2.83 / 1.37 | 5/7 | 0.27 / 0.01 | 0.76 | 1.00 | 2.43 | −2.3k |
| PRIMARY | 0.028 | +3206 (1.84) | +1281 | | | 5/7 | | | −0.44 | 0.99 | −4.3k |
| PRIMARY stress ×1.7 | 0.034 | +2871 (1.65) | +950 | | 2.36 / 0.72 | 5/7 | | | −0.89 | 0.54 | −5.0k |
| PRIMARY stress ×2.5 | 0.05 | +1977 (1.14) | +68 | | | 5/7 | | | −2.07 | −0.66 | −6.7k |
| PRIMARY δ 5 EUR | 0.02 | +2289 (1.32) | +382 | | | | | | | 0.71 | |
| cs5 L28 | 0.02 | +2016 (2.31) | +1065 | −28.9k | 2.73 / 1.30 | 5/7 | | 0.37 | 0.72 | 2.15 | −1.4k |
| cs5 L56 | 0.02 | +2102 (2.37) | +1131 | −28.9k | 2.64 / 1.43 | 6/7 | | 0.07 | 0.32 | 1.90 | −1.4k |
| cs10 L56 | 0.02 | +3678 (2.03) | +1653 | | | 6/7 | | | −0.05 | 1.40 | |
| cs15 L28 / L56 | 0.02 | +4571 (1.77) / +4492 (1.66) | | −89k | | | | | | 1.00 / 0.86 | |
| L14 (any cs) | 0.02 | t ≤ 1.23 | ≤ +85 | | h2 ≈ 0 | 4/7 | | | | ≤ 1.27 | |
| post-hoc: day-only cs5 L28 | 0.02 | +1968 (2.17) | +994 | −35.2k | 2.78 / 1.17 | 5/7 | | 0.41 | 0.74 | 2.06 | −1.5k |
| post-hoc: day-only cs10 L28 | 0.02 | +3611 (1.98) | +1627 | −71.1k | | 5/7 | | | 0.30 | 1.61 | −3.4k |

Full tables: `out_score.txt` and `out_extra.txt`. The night leg alone is worth about 0 (t ≈ 0.1). With a short sign,
solar shape at night is minus the day mean, so the overlay buys about 28 MW at night. That carries no edge, but it
also does no harm.

PRIMARY by month (k/day): Nov −4.6, Dec +3.4, Jan +2.0, Feb +8.3, Mar +3.5, Apr +7.6, **May (3 d) −35.5**.

Over the last 20 days the overlay swings from +56k to −58k per day. The 4 most recent days (04-30..05-03) are all
negative.

**Why it fails:**
1. **z = 1.59 < 2.** All of the evidence is from r3. Pre-r3 is flat (t 0.16), as expected for an adaptive sign when
   the effect is absent. So the result rests on the r3 t of 2.09.
2. **r3 is weakening.** The second-half t is 1.08, and the 13 days on the current live config lose −3.5k/day.
3. **Stress shrinks it but does not flip it.** It stays positive at ×1.7 (+2.9k, t 1.65), so the stress rule alone
   does not fail it. But at δ 5 EUR of midday-edge decay, ex-top-5 falls to +382.
4. **The cheapest variant is post-hoc.** The only z ≥ 2 configs at K 0.02 are cs5 L28 (z 2.15) and day-only cs5 L28
   (z 2.06). Both are grid picks after the primary failed, and both lose on the live-config days.

**Overlap with the live shape tilt (K 0.02, r3):**
- C2 over (live minus shape14x2): +4239/d.
- C2 over live: +3653/d. About 86% of the gain survives on top of the shape tilt.
- shape14x2 alone: +1913/d.
- Both together: +5566/d, against a sum of +6152 for the two separately, so the overlap is small.
- The two legs are mostly additive. That is not why it fails.

## Relation to mid180_size (d79ee87)

This is a replication with 18 more days and the jump40 + njump20 book.
- The independent rerun of mid180's "B: cs5 L56 add" (here at K 0.02, with night) gives z 1.90. Their value was 1.85.
- Their PASS_B for "C" came from removing BUY_OFF, not from the solar leg. Nothing here supports a solar leg of
  10 MW/GW or more.
- A cs5 leg stays "PROMISING". It is not a Tier B pass on pre-registered evidence.

## Caveats

- **No curve re-clear.** Local DA curves (`data/orders_decode/curves/`) end at 2026-12-02, so r3 could not be
  re-cleared. The 60 MW era re-clear at 180 was skipped to save time. Every number here is the linear K proxy.
- **The Ŝ leg is approximated.** For 2027-04-05..05-03 it is backed out of our actual fills. The overlay increment
  depends on it only through clipping, BUY_OFF and the K cross term.
- **The crowd stress is a K proxy.** It is K × 1.7 / 2.5 plus the midday δ, not the R2V6 curve-scaled crowd.

## If it is revisited, the live bot is missing an input

The spreads frame passed to `decide()` has only `delivery_utc`, `spread` and `da`, with no past solar forecasts.
So the trailing XS needs:
- a small per-day log of the brief's 24-hour provider-mean solar shape, like `wind_h23.json`, in `runs/live/`
- a seed from the VM r3 analysis, or it stays off for about 28 days

## Files

- `score.py`: panel, live book model, primary and grid, leak check, overlap → `out_score.txt`, `out_score.csv`
- `extra.py`: post-hoc day-only and night-only variants, last 20 days → `out_extra.txt`
