# sf_refit26 result (scored 2026-11-29 02:50 UTC, PREREG.md unchanged)

Arms re-run single-threaded (OMP_NUM_THREADS=1; the original 3 runs stalled >25 min on BLAS oversubscription, each arm takes ~3.5 min alone) into /tmp/sfrefit26_fast. score.py imports sf_mayjun/sf_wind_gap/sf60_refit2/sf_shadow, deleted in 6d5dfea; scored from those modules restored from 1a93120^ in a mirror root.

**Verdict: KILL, all arms.** No arm passes Tier A or B; refitting on live rows does not beat the frozen 2023–24 model.

```
2026-02-13
2026-05-24
days 585 (2025-01-10..2026-08-17), re-clear 585, proxy fallback 0, second-writer days 38, krejzac wind days 363
control (frozen rebuilt) primary 3711k, re-clear 3711k, proxy 3666k
                all    ex5          25H1          25H2          26H1          NEW         proxy     wind_days         other     z      A      B
arm                                                                                                                                            
w1      -75k t-0.25  -347k  -113k t-1.25  +224k t+1.39  -198k t-0.92  +12k t+0.12  -190k t-0.56   -80k t-0.33    +5k t+0.02 -0.33  False  False
w2      -53k t-0.12  -422k  -175k t-1.26  +467k t+1.89  -355k t-1.27   +9k t+0.06  -135k t-0.28   -71k t-0.21   +18k t+0.07 -0.29  False  False
wind    +10k t+0.04  -207k   +80k t+0.84    +5k t+0.03   -40k t-0.23  -35k t-0.47   +29k t+0.09  +144k t+0.65  -134k t-1.03  0.08  False  False
hl180  -464k t-0.82  -948k  -175k t-0.86  +498k t+1.52  -849k t-2.42  +62k t+0.28  -722k t-1.11  -246k t-0.55  -218k t-0.61 -0.74  False  False

excluding second-writer days (n=547): {'w1': '-125k t-0.43', 'w2': '-122k t-0.29', 'wind': '+14k t+0.06', 'hl180': '-586k t-1.05'}
```
