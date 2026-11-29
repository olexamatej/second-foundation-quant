# Strategy v3 Variants Evaluation (VM `sf-hackathon`)

Generated: `2026-11-28 20:30 UTC` on `sf-hackathon` (`/srv/hackathon/apps/second-foundation-quant`).

## 4 Evaluated Variants
1. **`v3_persist`** (D-1 morning persistence + NUC outage split + MeritDA): Adds strictly causal D-1 morning (00–11 UTC, `end_utc <= gate`) spread & 4-tech imbalance persistence, fuel-split returning outages (`NUC` vs non-NUC on archive), and a merit-order DA price predictor (commodities on archive; causal rolling recent DA levels `da_d1_morn`/`da_d7`/`da_d21`/`da_h7` on live).
2. **`v3_huber`** (Huber-IRLS Ridge + 180d recency decay + MeritDA): Replaces L2 Ridge with Huber-IRLS Ridge (`delta=35 EUR/MWh`) + 180-day exponential recency decay in both structural and final stages.
3. **`v3_regime`** (4-block diurnal regime Huber-Ridge + MeritDA): Fits 4 separate Huber-Ridge spread models + imbalance-to-spread vectors `c_block` for physical diurnal blocks: Night (`00-05`), Morning Ramp (`06-10`), Solar Midday (`11-16`), Evening Peak (`17-23`).
4. **`v3_ensemble_2sided`** (50/50 blend of `v3_huber` + `v3_regime` + 2-sided fullK), sized with full combined impact `K_TOTAL = 0.0281`, plus passive opposite-side limit tranches (`+18 EUR/MWh` buffer) utilizing the per-side order allowance to harvest herding overshoots.
