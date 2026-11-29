# sf_r8_sb: where does the recent 60 MW short bias come from?

Research only. No bot/ edits, no orders, no sf-* service touched. GETs only, spaced 1.1 s (`fetch.py`).

## PRE-REGISTRATION (written 02:25 UTC, before the extended Ŝ decomposition and before any re-clear)

Prior paired tests already checked (memory rule: no knob reversal on a recent window):
- Level / bias corrections of Ŝ: `research/sf60_level` FAIL (history Δ negative at all K), `research/live_recal` KILL
  (live-calibrated scale/bias), `research/sf_r5_nh` CTL constant-long shift t 1.09 / 0.51 / −0.68 (not significant).
- lag1: `research/sf_r3` keep ON; FINDINGS `no_lag1` KILL (t −1.95 history, −55k live).
- drift: FINDINGS wrong-side-fix `nodrift` live +136/d t 0.43, archive −389/d → KILL; `research/hour_block` DON'T SHIP.
- thermal: thermal-nuc live KILL as an edge (−90/d t −1.05), but removal on archive loses (t −3.2).

**Diagnosis rule (Q1/Q2).** The short is called *correct* (no fault) if, over the same window (last 100 / last 30
days, 06–23 UTC), the realised mean spread has the same sign as our mean net and |mean Ŝ_final| ≤ |mean spread|
(Ŝ not more short than the market). A component is called *faulty* only if it, alone, moves mean Ŝ against the
realised spread sign in the window AND its hourly correlation with spread is ≤ 0 in BOTH the full 60 MW window and
the last 100 days (i.e. not just a recent wobble). Fill asymmetry is a fault only if the sell/buy fill-rate gap
widened recently AND fills are worse on the side that turned out right (spread sign).

**Fix rule (Q3).** Only if a component is faulty by the rule above: re-clear the component-removed / corrected book
with `research/sf_re_re6/reclear.py` logic, paired daily Δ vs live H13 at K_self 0.0087/0.02/0.028. Tier B (small
tweak): combined z ≥ 2, Δ > 0 at all three K, ex-top-5 > 0, months reported, and the 550-day history Δ not
negative. Anything else → KILL. If no component is faulty → no fix proposed (verdict: bias is market, not model).

### Addendum (02:20 UTC, after the Q1/Q2 decomposition, BEFORE any re-clear)
Q1/Q2 flag only the **drift** term under the rule above (mean +1.52 vs spread −6.02 over the last 100 days;
hourly corr −0.098 all-60 MW and −0.161 last 100). Thermal fails the corr condition (+0.08 / +0.13). s_v2r is fine.
Fills do not meet the fill rule. Single candidate: **NODRIFT** = Ŝ_final − drift, same H13 ladder and anchor.
History sign check comes from the existing paired test `research/decide_drift/part1_out.txt`, 60 MW n1,
`B(K=0) − A (550d 23-07+)` = **−508 €/day, t −1.44** (FINDINGS wrong-side-fix `nodrift` archive −389/d).
That is negative, so by the fix rule NODRIFT is **KILL whatever the live re-clear says**. The live re-clear
(`reclear_nd.py`) is run only to report whether the drift term costs money live and how large that cost is.
It is not decision evidence.

## Results (written after running; `decomp.py` → `out/decomp.txt`, `reclear_nd.py` → `out/reclear_nd.txt`)

Data: hourly market and our net from `data/krejzac/days` (pinned to ≤ 2026-07-20). Ŝ components come from
`recompute.py`, a copy of sf_r5_nh's, run through 07-20 on the GET backfill in `/tmp/sf_r8`. It matches r5 exactly up
to 04-23 (04-24/25 differ because r5 had no feeds for those days). Against the live traded Ŝ (`shat_final`, 06-29..07-20,
528 h) the sign agrees on 98.3 % of hours with a mean offset < 1 €. Five days have no Ŝ (03-17..21: no round data).

### Q1: where the short comes from (06–23 UTC)
| window | mean spread | s_v2r | drift | thermal | Ŝ_final | P(Ŝ>0) | P(spread>0) | hit Ŝ | ordered share | filled share |
|---|---|---|---|---|---|---|---|---|---|---|
| all 60 MW (322 d) | +0.10 | −0.89 | +0.78 | +0.78 | +0.66 | 0.509 | 0.487 | 0.533 | −0.050 | +0.008 |
| last 100 (100 d) | **−6.02** | **−6.42** | +1.52 | +1.51 | −3.38 | 0.426 | 0.436 | 0.550 | −0.153 | −0.136 |
| last 30 (30 d) | **−9.46** | **−9.19** | +2.61 | +2.16 | −4.42 | 0.394 | 0.419 | 0.580 | −0.276 | −0.212 |
- The short is in **s_v2r** (the base model). It tracks the realised spread level almost one to one. Drift and thermal
  both pull **long** (about +1.5 each), against the market.
- **Fills are not the source.** Filled net is *less* short than ordered net (−0.136 vs −0.153). Over the last 100 days
  sells fill 0.78 when right vs 0.71 when wrong, and buys 0.72/0.73.
  Block detail: 10–15 buys fill 0.34–0.46 and 16–23 sells 0.44–0.68. These are D̂-profile underfills, not a sign bias.
- **The night cut is not the source.** It only dilutes the 24 h share; night spread over the last 100 days is −1.3.
- By month, Ŝ_final mean has the sign of the spread mean in Apr, May and Jun. Jul is Ŝ +0.26 vs spread −9.8, so
  drift + thermal (+4.7) flip it.

### Q2: market or model?
**The short is correct.** Over every recent window the market spread was more negative than our Ŝ, and direction hit
went *up* (0.533 → 0.550 → 0.580). Regimes over the last 100 days: buy days share −0.04 (−13.1k/d), sell days −0.13
(+22.4k/d), mixed −0.11 (+9.6k/d). Before 04-12 the shares were 0.00 / +0.02 / +0.04, so the model separates
regimes better now than it did. The loss on buy days is the cost of a correct short on a minority of days. It is
not a sign fault.
Drift meets the pre-registered fault rule: it pulls against the spread sign, with corr −0.10 / −0.16 hourly and
−0.14 / −0.22 daily.

### Q3: NODRIFT live re-clear (information only; pre-registered KILL on history)
313 days, 5560 h. ACT re-clear matches logged fills (max 0.001 MW). The BASE rebuild is on the same side as logged in 86.9 % of hours.
| window | K 0.0087 | K 0.02 | K 0.028 | ex-top-5 (K 0.02) | months +/− |
|---|---|---|---|---|---|
| all 60 MW (313 d) | +503/d, t 1.77 | +493/d, t 1.73 | +485/d, t 1.71 | +66.8k | 8/4 |
| last 100 (95 d) | +511, t 1.23 | +499, t 1.20 | +491, t 1.18 | −4.7k | 2/2 |
| last 30 (25 d) | −234, t −0.39 | −245, t −0.41 | −253, t −0.42 | −24.6k | 0/2 |
History (prior paired test, decide_drift part1, 550 d, 60 MW): **−508/d, t −1.44**.
**Verdict: KILL NODRIFT.** Live t is 1.73 < 2, the history Δ is negative, and the last 30 days are negative. NODRIFT
makes the book *more* short (mean net share +0.020 → +0.002). The short bias is not the problem, and removing drift
does not make us less short.
