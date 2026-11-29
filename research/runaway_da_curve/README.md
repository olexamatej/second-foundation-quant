# runaway_da_curve: do DA-curve features explain the EQF/Meow runaway?

Read-only research with a 12-minute time box. No game API calls, `bot/` untouched. Data: `data/lead180_runaway/` (Lufy VM, see its SCHEMA.md),
r3 2026-11-23..2027-09-18. Runaway window = 2027-05-15 onward. Scripts: `explain.py` (step 1, output in `out_explain.txt`), `incr.py` (step 2, output in `out_incr.txt`).

## Step 1: explanation test (`explain.py`)
Each gate-legal DA feature f_h is turned into a feature-strategy day PnL P_d = Σ_h f_h·s_h. Then I compute corr(team day PnL, P_d) and a walk-forward OOS R²
(expanding OLS, 60-day warm-up). Features (all from DA of D-1 and D-2, plus the DA-implied residual load view):
flat, chg_d, dev_d, shape_da1 = −demeaned DA_h(D-1) (sell D-1's expensive hours), shape_chg_h, da_resid_rl (DA(D-1) residual vs residual load).

| corr with team PnL | EQF before | EQF runaway | Meow before | Meow runaway | us before | us runaway |
|---|---:|---:|---:|---:|---:|---:|
| shape_da1 | −0.28 | **+0.37** | −0.14 | **+0.31** | −0.18 | +0.34 |
| chg_d | −0.11 | −0.14 | −0.09 | −0.01 | −0.18 | +0.07 |
| dev_d | −0.13 | +0.12 | −0.01 | +0.26 | −0.05 | +0.39 |
| da_resid_rl | +0.03 | −0.12 | +0.01 | −0.28 | −0.03 | −0.10 |

- Walk-forward OOS R² of day PnL on all DA features: EQF −0.14 before and **−0.23 runaway**; Meow −0.43 / +0.01. The DA features do not predict their PnL out of sample.
- The one consistent pattern is shape_da1. The "sell yesterday's expensive hours" factor itself flipped sign: unit PnL t −2.0 before 05-15 and +1.9 after.
  EQF's correlation with it flipped too (monthly corr −0.5..−0.1 Nov–Apr, then +0.2..+0.6 May–Sep). We show the same flip (+0.34). Our shape14 tilt's
  correlation with the factor went from −0.26 to +0.50, so this is a common regime in hour shape, not an EQF-specific DA edge.
  Partial corr of EQF with the factor, given our PnL and shape14: −0.21 before, +0.25 runaway.
- **Conclusion:** DA-curve information explains at most ~10% of EQF/Meow day-PnL variance in sample, and none out of sample. It does not explain the runaway.

## Step 2: one pre-registered increment (`incr.py`)
f_h = −z-scored DA_h(D-1) within the day, clipped ±1.5 and divided by 1.5. Overlay o = M·sign·f added to the **settled live net** (`our_net`, which is non-null
only from 2027-04-21, so n = 123 days, r3 only). q = clip(q0+o, ±180), and ΔPnL = (q−q0)(s+Kq0) − K(q²−q0²).
Cells: A adaptive sign (sign of the unit strategy's PnL over D-31..D-2, realised at lag 2) with M 15; B the same with M 30; C static sign with M 15 (control).

| cell (K 0.0195) | mean EUR/d (t) | h1 / h2 | runaway (t) | newest 60 (t) | ex-top-5 sum | worst day | months Apr..Sep |
|---|---|---|---|---|---|---|---|
| A adapt M15 | +678 (1.47) | +823 / +536 | +838 (1.82) | +496 (0.73) | +15.0k | −12.4k | +556 −1186 +812 +916 +1786 −1095 |
| B adapt M30 | +1280 (1.39) | +1559 / +1005 | +1599 (1.74) | +925 (0.68) | +20.9k | −24.8k | |
| C static M15 | +883 (1.93) | +1236 / +536 | +838 (1.82) | +496 (0.73) | +39.2k | −12.4k | −633 +3433 +812 +916 +1786 −1095 |

K = 0.03 changes little (A +663, t 1.44). Standalone unit strategy over all 278–299 r3 days: static t +0.22 (−2.38 before, +2.46 runaway); adaptive t +1.89 (+0.46 / +2.10).

## Verdict
- The angle does not explain EQF/Meow (OOS R² ≤ 0). **KILL as an explanation.**
- C static: KILL. The factor's sign flips between regimes, and C looks good here only because the book window starts 04-21.
- B: KILL (double the risk, lower t).
- A (adaptive DA-shape sign): PROMISING only. r3 t 1.47 over the book, newest 60 days t 0.7, Sep negative, and no hist run, so it cannot be Tier A or B.
  The factor is not crowd-based, so it can and should be tested on archive/r2 DA before going further. It probably overlaps our shape14 tilt (factor corr +0.5 in the runaway).
