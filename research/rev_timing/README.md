# rev_timing: do pre-gate forecast vintages carry an edge beyond the midnight jump?

Research only. No game API calls, no SSH, nothing in `bot/` edited, no deploy.

## 1. Vintage map (done before the pre-registration; `vintages.py` → `out_vintages.txt`)

Sources:
- The VM read-only API `weather` endpoint has one value per provider and hour (`forecasters[4]`, `da_view`, realised). It has no issue time.
- The `rounds/{id}` brief has one 24-hour `outlook` for D, `history_revision` 0, and no issue time.
- The only source of vintages is the game feed `get_forecasts` (`create_date_utc`, 15-minute values). The bot reads it live. Research may not call it. GET caches of it on disk:
  - `data/live_forecasts/<D>.json`: 2025-01-01..2026-10-17.
  - `../sf-cleanroom/data/live/forecasts.parquet`: delivery 2025-01-01..2027-07-01. This one is used here.
  - The sealed clean-room holdout (`sf-cleanroom-build/holdout`) is NOT used.

Findings:
- Every delivery hour of D has exactly three runs per provider and technology. They are issued at **D-2 19:00** (v19, lead 17 h to the gate), **D-1 03:00** (v03, lead 9 h) and **D-1 11:00** (v11, lead 1 h). Each run covers day D only.
- All three runs come before the 12:00 D-1 gate. No run is issued at D-1 06/09 UTC, and no run is issued between 11:00 and the gate.
- **The gate brief's outlook is the v11 run exactly.** Mean |outlook − v11| is 0.0 MW for every provider and technology. Against v03 it is 100–540 MW and against v19 150–780 MW.
- So every team's brief already holds the latest pre-gate vintage, and no fresher vintage exists before the gate. The hypothesis in its literal form ("crowd prices an older snapshot, a newer vintage exists") is false.
- What remains testable is **revision momentum**: whether the intra-D-1 revision v11 − v19 (or v11 − v03) predicts the realised price beyond the live R_hat.
- The midnight jump `jz` compares D 00:00 (v11 of D, issued D-1 11:00) with D-1 23:00 (v11 of D-1, issued D-2 11:00). It therefore contains this revision plus an 8-hour vintage step. The decomposition is a diagnostic in `out_vintages.txt`.
- **Fresh holdout (delivery 2027-08-08+) is impossible.** No vintage data for those days exists on disk, and getting it needs a game-API call. So Tier A and Tier B cannot be met, and the best possible verdict is PROMISING.

## 2. PRE-REGISTRATION (written before any PnL below was computed)

Base book: live 2a9c2b4 `NEW` exactly as `research/audit_2a9c2b4/h2h.py`. Center `c0 = r_hat_ew + 0.60·q0 + ne + ld`, convex ladder 8/44, cap 60 (R2) or 180 (R3).

Revision features per hour of D, in GW: `rev_tech = blend(v11) − blend(vXX)`, with the DA_WEIGHTS blend and tech ∈ {wind, load, solar}. Every row is asserted `create_date ≤ D-1 12:00`.

Candidate center: `c = c0 + Σ_tech γ_tech,D · rev_tech(h)`, on all 24 hours.

γ_D is fitted walk-forward by OLS of `y = rt − (r_hat_ew + ne + ld)` on `[1, rev_wind, rev_load, rev_solar]`. The intercept is fitted but not applied.
- Training uses all hours of delivery days ≤ D−2 from 2025-01-01 (R1 included as training only), expanding window.
- At least 90 training days are required, else γ = 0. Refit for every day.
- No other knob.

Arms:
- **P1 REV19 (primary)**: vXX = v19 (v11 − v19, the full pre-gate revision).
- **P2 REV03**: vXX = v03 (v11 − v03, the last 8 h revision).
- Fix variants, used only if P1 fails:
  - **F1 WREV19**: P1 with wind only, which has prior evidence in research/dayside3_wind WREV.
  - **F2 REV19h**: P1 with γ × 0.5.

Evaluation:
- Re-clear 1:1 on released DA curves with our own logged orders stripped, as in the audit. k = 0.02 headline, plus 0.0087 and 0.028.
- Days are 2025-07-31..2027-07-01, where vintage coverage ends.
- Windows: R2a (..2026-03-31) and R2b (2026-04-01..11-22) at the real 60 MW cap. R3 at 180 MW (11-23..07-01) by month, with H1 (..2027-03-31) and H2 (04-01..07-01).
- Statistics: paired Δ = candidate − NEW per day, t, ex-top-5, worst day. `t_hist` = all 2025-07-31..2027-07-01 days.
- Fresh 08-08+: N/A, see §1.
- Verdict:
  - Tier A and B need fresh, so they are unreachable.
  - **PROMISING** if t_hist ≥ 2, ex-top-5 > 0, the R3 sign is positive and no R3 half has t < −1.
  - Otherwise **KILL**.

## 3. RESULTS
(filled after the run)
