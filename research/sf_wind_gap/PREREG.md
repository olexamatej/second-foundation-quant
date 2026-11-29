# sf_wind_gap pre-registration (written 2026-11-29 after the decomposition and feature scan, before any PnL scoring)

There are 5 candidates in total. Every input is known at the gate (D−1 12:00 UTC). Wind features use the provider runs l1/l9 (issued 11:00 and 03:00 D−1).
Thresholds come from the trailing 90 delivery days strictly before D, using only those days' gate forecasts. There is no re-tuning after scoring.

| id | rule | hypothesis (from the decomposition) |
|---|---|---|
| W1 f1f4 | Ŝ' = Ŝ + 2·(wind_f1 − wind_f4)/1000 | The provider weights are stale (sf_factor_atlas windf4f1 a=2, frozen). |
| W2 rev | Ŝ' = Ŝ + 5·wind_rev9_da/1000 (blended l1 − l9) | Ŝ over-reacts to the D−1 wind revision. In the top revision quintile Ŝ is −17 against a spread of −2. |
| W3 lowdisp | cap × 0.5 when wind_disp < trailing p20 | Our edge per hour is small when the providers agree (sign-PnL vs dispersion t +2.35). |
| W4 hiwind-tilt | Ŝ' = Ŝ − 3 when wind consensus > trailing p80 | Copy the field's short lean on windy days (median −9.4 MW on wind days vs −4.2 on other days). |
| W5 hiwind-half | cap × 0.5 when wind consensus > trailing p80 | We earn ≈ 0 per hour in the top wind quintile, and the big upward misses lose −410k. |

Not re-tested:
- WIND_LEVEL. Prior paired tests disagree: archive −261 €/d at t −1.59, live dev +659 at t 2.13. sf_mayjun 44b81e4 failed it. Reversing it on a recent window is forbidden.
- F20, already covered by sf_mayjun and sf_shadow.
- A generic day-direction tilt, killed in sf_r8_dd.

Scoring:
- History: the 550-day engine, with DA-curve re-clear, self-impact 0.0195, the rs.ladder v2rs+H13 book, cap 60 and 10 orders. The base must reproduce 8259.2k.
- Live proxy: q·spread − 0.02q² on the rebuilt current-config Ŝ, night off, cap 60, 2025-01..2026-07-16.
- Live re-clear: the research/sf_mayjun/cf.py method on every day with released curves.
- The newest block, 2026-06-01..07-16, is reported separately as out-of-sample.
- Tiers follow the task. Tier A: t_hist ≥ 2, live not worse, ex-top5 > 0. Tier B: same sign in history and live, z = (t_hist + t_live)/√2 ≥ 2, no catastrophic sub-window.
