# sf_wind180: 180 MW-only re-evaluation of the sf_refit26 `wind` arm

PREREG.md was committed before any scoring (b4c204a).

**Verdict: FAIL.** Gate 1 (physics) fails and Gate 2 (stress) fails. The official-data check passes. Nothing for
bot/, and no diff is proposed.

## Arm reproduction
walk.py is a verbatim copy of sf_refit26/walk.py. The only change is OUT = /tmp/sfwind180.
- On all 585 sf_refit26 days, the rebuilt `frozen` and `wind` arms equal the cached sf_refit26 files to 2e-13. This
  is float noise, not bit-for-bit.
- The walk now also covers 2026-08-18..12-06, which gives 111 more days.

## Gate 1: physics (out_physics.txt): FAIL
Target e = wind_mw − wind_da (MW, frozen DA blend).
- **Data substitute:** refit26 live rows. data/canonical and live.sqlite3 are absent locally.
- Predictors: ê1 = ê0 + b̂·ΔŜ, with b̂ fitted walk-forward and no intercept. b̂ median is −17.6 MW per €/MWh.

| window | n | MAE ê0 | MAE ê1 | corr ê0 | corr ê1 | corr(ΔŜ, e−ê0) |
|---|---|---|---|---|---|---|
| 2025 (06-30..) | 185 d | 1521.2 MW | 1526.7 MW (boot 5–95% of gain −11.1..−0.5) | 0.358 | 0.349 | −0.017 |
| 2026 (..12-06) | 340 d | 1742.9 MW | 1746.5 MW | 0.260 | 0.264 | −0.063 |

The arm's ΔŜ carries almost no information about the physical wind imbalance, and MAE gets worse in both halves.
Whatever it earns at 180 MW is a spread-residual fit (corr(ΔŜ, spread − Ŝ_frozen) +0.02 / +0.08), not wind physics.

## Gate 2: trading, 180 MW β 0.10, re-clear (out_score.txt): FAIL on stress
Days 2025-01-10..2026-08-17 (585, all re-cleared). Control is the frozen book, rebuilt: +7,813 €/day at k 0.02. The
arm makes +8,550 €/day.

| world | k | 2025 Δ | 2026 Δ | all Δ (€/d) | t | ex5 | months +/− | SR | MaxDD |
|---|---|---|---|---|---|---|---|---|---|
| ×1.0 | 0.0087 | +268k | +182k | +450k (+770) | 1.97 | +198k | 9/8 | 1.55 | 96k |
| ×1.0 | 0.02 | +257k (t 1.82) | +174k (t 0.97) | +431k (+737) | 1.89 | +180k | 9/8 | 1.49 | 97k |
| ×1.0 | 0.028 | +249k | +169k | +418k (+714) | 1.84 | +167k | 9/8 | 1.45 | 98k |
| ×1.7 | 0.0087 | +75k | +56k | +131k (+295) | 0.66 | −71k | 8/8 | 0.60 | 107k |
| ×1.7 | 0.02 | +64k | +48k | +112k (+253) | 0.56 | −88k | 7/9 | 0.51 | 110k |
| ×1.7 | 0.028 | +56k | +43k | +99k (+223) | 0.50 | −101k | 7/9 | 0.45 | 112k |
| ×2.5 | 0.0087 | −11k | +9k | **−2k** (−5) | −0.01 | −197k | 4/12 | −0.01 | 123k |
| ×2.5 | 0.02 | −22k | +1k | **−21k** (−47) | −0.10 | −214k | 4/12 | −0.09 | 128k |
| ×2.5 | 0.028 | −30k | −4k | **−34k** (−77) | −0.17 | −227k | 4/12 | −0.15 | 131k |

Stress rows cover the 444 days with decoded crowd (2025-05-16..). The registered criteria:
1. Halves positive or t ≥ 1.8: **yes**.
2. ex5 > 0: **yes** (2026 alone has ex5 −70k).
3. No loss in the stress worlds: **no**. Every k loses at ×2.5.

The arm adds size in the crowd's direction. Its edge shrinks about 75% at ×1.7 and is gone at ×2.5.

At β 0.05 (current live, information only), the pattern is the same: ×1.0 gives +219k (t 1.88), and ×2.5 gives
−3k at k 0.02.

## Official round 2 data (out_parity_official.txt, out_score.txt): pass
- Not run through sf-harness. The official briefs have the outlook only, and v2 needs the forecasts/notices EXTRA_COLS.
- Instead, the pinned snapshot was copied read-only from the VM run folder whose r2off-team run is
  20261129T022850Z_dev_r2_team_receipts_5466d5. It went to /tmp/sfwind180/r2off. The fingerprint aa86fb690054b77e
  was not recomputed.
- Input parity: on all 383 overlap days (2025-07-31..2026-08-17), the official outlook (12 forecaster columns,
  installed, thermal announced) is identical to the rebuilt brief (max |Δ| 0). DA and settlement are also identical.
- Official re-clear at k 0.02: Δ +274k (+715/d), t 1.34, ex5 +29k, months 6+/8−.
- Fixed-price proxy on official spreads: +260k, t 1.20.

## Later days and live 180 MW diagnostic (not gates)
- **2026-08-18..12-06 (111 days, re-clear):** Δ +23k, t 0.24, ex5 −113k.
- **First live 180 MW days, 2026-11-23..12-02 (10 days, 180 h; out_live180.txt):**
  - corr(Ŝ′, spread): logged −0.466, frozen −0.462, wind −0.442.
  - Hit rate: wind 0.356 vs frozen 0.350.
  - β 0.10 re-clear: frozen −34.4k/d, wind −33.3k/d (Δ +1.0k/d, t 0.31).
  - The arm is marginally less wrong, but it has the same sign problem. N is tiny.

## Reproduce
```
OMP_NUM_THREADS=1 .venv/bin/python research/sf_wind180/walk.py rows && ... walk.py frozen wind
.venv/bin/python research/sf_wind180/physics.py          > out_physics.txt
(cd research/sf_wind180 && ../../.venv/bin/python score.py)   # -> out_score.txt (needs /tmp/sfwind180/r2off copy)
.venv/bin/python research/sf_wind180/parity_official.py  > out_parity_official.txt
.venv/bin/python research/sf_wind180/live180.py          > out_live180.txt
```
