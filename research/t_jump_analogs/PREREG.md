# Pre-registration (written after the gross screen, before any increment numbers)

Screen survivors (out_screen.txt, out_screen2.txt):
- the wind jump in hours 18-23: gross +22/+29 EUR/day per MW/z, t 1.8 in both R2 and R3;
- walk-forward per-provider weights: corr 0.98 with live z, and the same per-unit t. Tested once, rescaled to live z's std.

Killed at screen: load mean/per-provider jumps (own-error corr ~0, R3 t < 1; load_f2 is already in rhatu),
thermal announced jump (no persistence, t < 1.5), solar sunrise vs D-1 (sign flips R2 -> R3), da_view jump (corr 0.95,
residual ~0).

Base = actual live net (team.net_energy_mwh, NaN = 0). Total q clipped to the day's cap. z = live provider-mean z.
- **C1 EVE20**: Δq_h = 20·z for h 18-23.
- **C2 EVE40**: Δq_h = 40·z for h 18-23.
- **C3 WFW**: Δq_h = c_h·(z̃_wf − z), with c_h = 80·w(h) by day and 40 at night. z̃_wf = WF ridge-weighted provider jump
  (fit on days ≤ D−2), rescaled by the expanding std ratio std(z)/std(z_wf) over days ≤ D−2.

Scoring: proxy at K 0.0195 and 0.03; curve re-clear (market order on top of released curve, realised k 0.0195) on curve
days. Placebo: 200 circular shifts of z by day for any config that passes.
