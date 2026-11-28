# Night hours (20–23, 0–5 UTC): structural loser or 60 MW noise?

Angle B of the 60 MW post-mortem (live rank 1 → 6, 2025-07-31..). Read-only; `bot/` unchanged.

## Pre-registration (written before looking at results)
Night = UTC hours 20,21,22,23,0,1,2,3,4,5. Day = 6–19.
Variants vs base (live strategy as traded):
- `skip_night`: q = 0 in night hours.
- `half_night`: q/2 in night hours. With linear self-impact K, pnl(q/2) = pnl/2 + K·q²/4 (K ∈ {0.0087, 0.02, 0.028}).
- `conf_night`: in night hours, trade only if |Ŝ| ≥ that hour's median |Ŝ| over the trailing 60 days (causal,
  days ≤ D−1); otherwise q = 0. History uses the walk-forward Ŝ; live uses the logged Ŝ_v2r store (proxy).
Decision rule: recommend a variant for 180 MW only if (1) history Δ ≥ 0 at 60 and 180 MW, (2) Δ > 0 at all three
K, (3) still > 0 after dropping top-5 Δ days, (4) more positive than negative months, (5) live 60 MW paired t ≥ 2.5.
Otherwise: no change. "Night loses on 60 MW live" alone is not evidence.

## Data
- History: `research/hour_block/out/h_{a,b,c}.parquet`, variant `base` = v2rs walk-forward 2023-07..2024-12
  (550 d, DA-curve clearing, realised self-impact, 20/60/180 MW). No wind-level/thermal overlays.
- Live: VM `runs/live/pnl.jsonl` (all v2* rounds; 20 MW until 07-30, 60 MW after) and `runs/live/v2rb_shat.jsonl`
  (Ŝ_v2r before drift shift / wind / thermal), copied to /tmp (not committed).

## Result (`hours.py`, full tables in `out/results.md`)
**Verdict: NO CHANGE. All three pre-registered night variants fail the gate on history by a wide margin.**

| set | night PnL (daily t) | night hit | day PnL (t) | day hit | night months +/− |
|---|---|---|---|---|---|
| hist 60 MW 2023-07..2024-12 (550 d) | +3.12M (t 9.9) | 0.62 | — | 0.59 | 18 / 0 |
| live 20 MW 01-05..07-30 (207 d) | +313k (t 4.44) | 0.58 | +586k (t 4.14) | 0.61 | 7 / 0 |
| live 60 MW 07-31..09-04 (36 d) | −160k (t −2.33) | 0.37 | +273k (t 1.34) | 0.53 | 1 / 2 |

Variant Δ vs base (same for all K unless noted; half_night K-dependence is only the q²/4 term):
- `skip_night`: hist 60 −3.12M (t −9.9), hist 180 −7.19M (t −8.1), 0/18 months; live 20 −313k (t −4.4); live 60 +160k (t +2.33, drop-5 +37k).
- `half_night`: hist 180 −3.35M / −3.04M / −2.82M at K 0.0087/0.02/0.028 (t −6.4..−7.5); live 60 +82..+86k (t 2.39..2.52, drop-5 +20..24k).
- `conf_night`: hist 60 −489k (t −3.4), hist 180 −780k (t −2.3), 4–6 / 12–14 months; live 60 +69k (t 2.06).
Only the 36-day live 60 MW window favours any variant, and only `half_night` at K 0.028 reaches t 2.5 there. That
window was picked after seeing the loss.

**The night weakness predates 60 MW.** Ŝ_v2r sign hit on night hours, live by month: Mar .62, Apr .62, May .63,
Jun .55, **Jul .44 (all 20 MW)**, Aug .39, Sep (4 d) .53. History has no summer dip (Jul/Aug 2023/24 night hit
.58–.64). So this is a live regime shift that started in July, not an effect of 60 MW size. It is not yet proven
persistent: four weeks of data, and the first Sep days are back near .5.

**All-sell run 08-20..08-26 comes from base Ŝ_v2r, not from overlays.** The executed side agrees with the
Ŝ_v2r sign in 88–100 % of hours on those days (flip share 0–12 %). Ŝ_v2r daily mean was −13.6, −9.1, −18.1, −13.1,
−5.2, −1.5, −9.7. The recomputed drift shift is small (−1.1..+2.0) and so are the wind/thermal overlays, which flip
almost nothing. Selling was right on 08-20/22/23 (spread −9, −19, −5). The losses on 08-24/25/26 are days where
realised − DA came in at +59/+22/+56 against a mildly negative Ŝ_v2r. These are big positive-spread days the model
missed, a level miss across the whole day, not a night-hour sign problem.
The live 60 MW mean spread in hours 10–14 is +19..+34, against ≈0 on history and on 20 MW live.
