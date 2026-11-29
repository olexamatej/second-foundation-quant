# runaway_when_earn: where and when EQF and Meow earn compared with us (r3, 180 MW)

Data: VM shared dataset `data/lead180_runaway/` (teams_day, hours, forecasts) and r2 VM analysis `data/live180_incr/r2_*.csv` for history.
No API calls, nothing in bot/ was changed, no live change. The runaway window starts at 2027-05-15 (127 days). The pre window is 173 days.

## Step 1: decomposition (`step1.py` → `out_step1.txt`)
I regressed day PnL on the hour-block spread sums (night 0-5, morn 6-9, solar 10-13, eve 14-19, late 20-23), which follows the lead180_reverse logic.
I also regressed it on the VM spread components. R² is 5-fold contiguous CV.

| window | team | mean PnL/day | in-sample R² (blocks) | CV R² (blocks) | CV R² (components) | implied MW night/morn/solar/eve/late |
|---|---|---:|---:|---:|---:|---|
| pre | EQF | 2151 | 0.11 | -0.06 | -0.10 | -14/+77/-97/+20/-78 |
| pre | Meow | 6980 | 0.09 | -0.09 | -0.14 | -36/+59/-47/+32/-47 |
| run | EQF | 16660 | 0.26 | **0.15** | 0.09 | -75/-10/**+152**/-83/-18 |
| run | Meow | 13041 | 0.23 | 0.07 | 0.09 | -34/+16/+76/+3/-42 |
| run | us | 6520 | 0.11 | 0.01 | -0.04 | +22/-13/+49/+9/-53 (exact mean net: solar +27) |

What the fits show:
- Block structure explains little. The best case is EQF in the runaway window, at CV R² 0.15.
- In-sample attribution of the EQF−us gap in the runaway window (+10.1k/day):
  - solar block: about +5.1k (EQF 7.6k vs us 2.5k)
  - night: about +3.3k (EQF short, us long)
  - the constant: about +2.6k (unexplained)
- EQF's midday loading flipped from -97 MW before the window to +152 MW in it. That flip is not a stable rule.

Regime buckets in the runaway window, as summed kEUR (EQF / Meow / us):
- **Solar component, top tercile:** 2297 / 2245 / 819. This is the largest gap, about 1.5M each. In the bottom two terciles all three teams are near 0 or negative.
- **Wind component, most negative tercile:** 1457 / 783 / 444. This is the second largest gap, about 1.0M for EQF.
- **Positive-spread days:** 1457 / 1756 / 885. **Negative-spread days:** 659 / -100 / -57. EQF also earns on negative days, but we and Meow do not.
- **Weekdays:** 1159 / 489 / -49. **Weekends:** 957 / 1167 / 877. On weekdays we are flat while EQF earns.
- Our exact block PnL in the runaway window (our_net·spread) is positive in every block except morning (-15k). We are not losing money in any one block. We simply earn less on high-solar and negative-wind days.

Day-PnL correlations in the runaway window: EQF–us 0.42, Meow–us 0.48, EQF–Meow 0.49.

## Gate-legal signal check for the wind bucket (`prov.py`, `cand.py`)
The wind component is predictable at the gate only through how the four providers differ from the DA-weighted view.
- The equal-weight provider mean minus `da_view`, converted to EUR via `spread_per_mw`, has a day correlation with c_wind of +0.34 before the window and +0.33 in it.
- Provider 1, which carries the 0.664 DA weight, is the worst wind forecaster.
- No solar or load provider deviation is stable across both windows. Solar provider 3 flips from +0.08 to -0.29, and load providers flip sign.
- The correlation of team PnL with the PnL of a wind-fd trader is:
  - pre: EQF 0.43, Meow 0.45, us 0.32
  - runaway: **EQF -0.06, Meow -0.02**, us -0.11

  So the wind-fd edge does **not** explain the runaway.

Candidate WFD_g (pre-registered: g ∈ {2, 4} MW per EUR of hourly wind sw; K ∈ {0.0195, 0.03}) as an increment over the logged live book. The method is the same as opp180_meow, and this is the same family as its C2:

| arm | hist r2 (t) | r3 inc (t) | ex-top-5 | worst day | H1 / H2 | newest 60 | runaway | z | tier |
|---|---|---|---:|---:|---|---:|---:|---:|---|
| g2 K.0195 | +1793 (2.39) | +1276 (1.24) | +32 | -67k | 2458 / 94 | +284 (t 0.17) | +137 | 2.57 | A/B on paper |
| g2 K.03 | +1671 (2.23) | +1186 (1.15) | -54 | -68k | 2324 / 48 | +266 | +102 | 2.39 | B only |
| g4 K.0195 | +3137 (2.10) | +2241 (1.10) | -234 | -126k | 4675 / -193 | +86 | -107 | 2.26 | B only |
| g4 K.03 | +2651 (1.78) | +1882 (0.92) | -577 | -128k | 4210 / -445 | -114 | -326 | 1.91 | none |

By month (g2, K 0.0195), in EUR/day:

| Nov | Dec | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| -2.5k | +0.7k | +1.5k | +0.5k | +9.8k | +1.0k | -4.4k | +4.1k | +1.6k | -1.6k | 0 |

The r3 gain comes almost entirely from March and from the first half. In the second half, the newest 60 days and the runaway window the arm is at about 0. Ex-top-5 is about 0.

## Verdict
**KILL for this angle.**
- Regime and block decomposition explains at most 15% (CV R²) of EQF's day PnL in the runaway window, and about 7% of Meow's.
- The gap sits in high-solar and negative-wind days. The block attribution is unstable: EQF's midday sign flipped.
- The only gate-legal handle on the wind bucket, the equal-weight provider deviation, explained the leaders before May but not in the runaway (corr about 0).
- As an increment, that handle earns nothing in the second half, the newest 60 days or the runaway window. Its marginal Tier A pass at g2 depends on ex-top-5 being +32, so it is not deployable.
- This is not a fix for our long bias either. Our block PnL is positive in every block in the runaway window.
