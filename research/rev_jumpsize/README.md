# rev_jumpsize: walk-forward jump sizes and hour coverage on top of live 2a9c2b4

Research only. No `bot/` edits, no deploy, no game API, no SSH.

## Pre-registration (written before any result was computed)

**Baseline (= live book since 2027-09-11):** the audit's `NEW` (research/audit_2a9c2b4/h2h.py):
ladder 8/44 around `c = r_hat_ew + 0.60*q0 + ne + ld`, with
- `q0 = 40*jz` (h<6), else `0.025*S/0.039 + 2*sh + 80*jz*jw` (clip ±cap)  -> term **D** (wind jump MW, 80 day / 40 night)
- `ne = 25*jz` (h<6) -> term **N**; `12*jz` (h>=18) -> term **E**
- `ld = -6*jlz*(1 if h<12 else 0.5)` -> term **L**

**Grid:** multiplier m in {0.5, 0.75, 1.0, 1.25, 1.5} per term (N, E, L, D).

**Walk-forward (primary candidate `WF`):** for each calendar month M, window = delivery days in
[first(M) − 90 d, first(M) − 2 d] (last day fully settled before the gate of first(M)); need ≥ 60 days.
For each term separately, pick m maximising mean daily PnL (k 0.02) over the window with the other
terms at 1x (ties → closer to 1x); compose the four picks; score the composed book on month M.
Scored months: 2025-11 .. 2027-09 (curves end 2027-09-21).

Diagnostics (not candidates): single-term WF (one term WF, others 1x); static fixed multipliers (all 16 off-1x).

**Hour-coverage variants (fixed 1x sizes):**
- `XN`: night EUR jump +25 on h 00-07 (was 00-05)
- `XE`: evening EUR jump +12 on h 16-23 (was 18-23)
- `XNE`: both

**Pre-registered fix variants** (run only if the matching primary fails):
- `WF-F1`: WF with grid restricted to {0.75, 1.0, 1.25}
- `WF-F2`: WF with expanding window (all days from 2025-07-31 to first(M) − 2 d)
- `XNE-F1`: extension hours at half size (h 06-07 +12.5, h 16-17 +6)

**Scoring:** increment candidate − baseline, audit 1:1 DA-curve re-clear with own MW stripped,
PnL `q·(rt − k·(q − q_own) − cp)`, k 0.02 (also 0.0087 / 0.028; the WF choice always uses k 0.02).
Real caps (60 MW before 2026-11-23, 180 after) plus R2a/R2b at 180 MW ("R2@60" means real cap 60).
Windows: R2a (..2026-03-31), R2b (2026-04-01..11-22), R3 by month, R3 H1 (..2027-03-31) / H2 (04-01..08-07),
**hist** = all scored days < 2027-08-08, **fresh** = 2027-08-08 .. 2027-09-21.
Tier A: paired t_hist ≥ 2, fresh not worse, ex-top-5 > 0. Tier B: same sign hist & fresh and
z = (t_hist + t_fresh)/√2 ≥ 2.

**Overfit note (pre-stated):** the 1x sizes were tuned on 2025-07-31..2027-08-07 (and the day jump was
raised several times on recent data), so on `hist` the 1x baseline has in-sample advantage that WF does
not. Only `fresh` is a fair head-to-head; hist is biased *against* WF.

## Run notes (after pre-registration, before reading results)

- `h2h_js.py` = audit `h2h.py` frame/R_hat/strip/re-clear, unchanged; harness base rebuilt to 2027-09-22 with the audit's `prep.py`;
  curves `data/orders_decode ∪ data/sf_shadow` to **2027-09-21** (no curve fetch). Own books for the strip: local
  `runs/live/pnl.jsonl` snapshot 05:10 (`data/rev_jumpsize/pnl_local_0510.jsonl`) chained with the VM-log copy already on disk
  (`pnl_vm_0441.jsonl`, no VM call); on the 514 overlapping days both logs agree exactly. 773 days 2025-07-31..2027-09-21.
  (A first run with an older 606-day local snapshot had a 2026-08..2027-03 hole; discarded before analysis.)
- Validation: BASE level R3 ..08-07 **+22,589/d** = audit NEW +22.6k. Fresh 08-08..09-21 (45 d) BASE level +5.5k/d.
- All candidates and the pre-registered fix variants were computed in one batch; the fixes are judged only because every
  matching primary failed. WF is scored 2025-11..2027-09 (n hist 635), fixed variants on all days (n hist 728).

## Results (increment over BASE, k 0.02, real caps; full output `results.txt`)

| cand | hist Δ/d (t) | ex-top-5 | FRESH Δ/d (t) | z | worst day | R3 ..08-07 | R2a@60 / R2b@60 | R2a@180 / R2b@180 | verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **WF** | −463 (−0.82) | −999 | **−4,407 (−1.08)** | −1.34 | −107k | −1.1k | −0.5k / +0.2k | −3.7k / −0.6k | KILL |
| WF-F1 {.75,1,1.25} | −103 (−0.29) | −458 | −2,302 (−1.12) | −0.99 | −55k | −0.3k | −0.2k / +0.1k | −1.7k / −0.4k | KILL |
| WF-F2 expanding | +826 (+1.16) | +81 | −4,811 (−1.13) | +0.02 | −115k | +1.6k | +0.3k / +0.3k | −0.9k / −0.4k | KILL |
| **XN** night 00-07 | +40 (+0.30) | −101 | −162 (−0.44) | −0.10 | −33k | −0.2k | +0.1k / +0.2k | −0.0k / −0.1k | KILL |
| **XE** eve 16-23 | −12 (−0.13) | −84 | −1,462 (−1.61) | −1.23 | −35k | −0.2k | −0.0k / +0.2k | −0.3k / +0.2k | KILL |
| **XNE** both | +28 (+0.16) | −129 | −1,624 (−1.57) | −0.99 | −44k | −0.4k | +0.1k / +0.4k | −0.3k / +0.2k | KILL |
| XNE-F1 half ext | +41 (+0.41) | −53 | −930 (−1.51) | −0.78 | −20k | −0.2k | +0.1k / +0.2k | −0.2k / +0.0k | KILL |

R3 by month (Δ k/d) WF: XI −11.5, XII −4.5, I −0.6, II −2.1, III +0.4, IV +1.6, V +3.8, VI −3.7, VII +1.3, VIII −9.2, IX(1-21) +0.3.
H1/H2: WF −2.3k (t −1.30) / +0.1k; XNE −0.7k / +0.0k. k 0.0087 / 0.028 change nothing (WF fresh −4.1k / −4.6k; XNE −1.5k / −1.7k).

**Diagnostics (not candidates; static one-term multipliers, hist are in-sample for 1x):**

| term | 0.5x hist / fresh | 0.75x | 1.25x | 1.5x |
|---|---|---|---|---|
| N night EUR | −358 (t −2.13) / −22 | −137 / +30 | +72 / −38 | +123 / +186 |
| E eve EUR | −314 (t −2.12) / −407 | −188 (t −2.36) / −360 | +91 / +86 | +125 / +50 |
| L load EUR | −337 (t −2.46) / −114 | −124 / +51 | +133 (t 1.84) / −83 | +204 / −293 |
| D day wind MW | −1,639 (t −2.55) / **+4,161** | −570 / **+2,657** | +326 / **−2,881** | +506 / **−5,629 (t −1.59)** |

- Single-term WF (others 1x): S-N +72/−128, S-E −389 (t −2.34)/−70, S-L +22/+303, S-D −102/−5,101. Nothing passes.

## Verdict: KILL (all 3 primaries, all 3 fixes)

- **Walk-forward size choice loses money.** The trailing optimiser sits at the grid edge (1.5x on N and D in most months,
  `picks.json`), i.e. it chases size: +4.9 MW mean |q| in hist, and the extra size is paid back on the bad
  months (2026-11 −11.5k, 2027-08 −9.2k). On the only fair head-to-head (fresh, where 1x is also out-of-sample) WF is −4.4k/d.
- **Hour extension adds nothing.** Night 06-07 is ≈0; evening 16-17 is negative on fresh (−1.5k/d, t −1.6) and ≈0 in hist.
- **1x is close to a local optimum for N/E/L** in hist (0.5x/0.75x lose with t ≈ −2, 1.25x/1.5x gain ≤ +0.2k with t < 2 and
  ~0 on fresh). That 1x looks optimal in hist is expected, since it was tuned there.
- **Overfit warning on the day wind jump D (80/40 MW/z, raised 20→40→60→80 on earlier windows):** on fresh, every step up
  loses (1.25x −2.9k, 1.5x −5.6k) and every step down gains (0.75x +2.7k, 0.5x +4.2k), against hist where smaller D loses
  (0.5x t −2.55). This is a 45-day window with t < 1.6 and per the no-recent-window-flip rule it is **not** a proposal to cut D;
  it is evidence that **raising D further is not supported** and that the D-size gain in hist is in-sample leverage.
  Re-check D 0.75x vs 1x once curves after 09-21 exist (fresh n ≥ 90).

## Files

- `h2h_js.py` → `/tmp/rev_jumpsize/h2h.parquet` + `picks.json` (monthly WF picks N,E,L,D); `analyze.py` → `results.txt`.
