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

## 3. RESULTS (`rev.py` → `analyze.py` → `out_analyze.txt`)

Validation:
- Re-clear of our own book vs actual PnL: corr 1.0000, +2545 vs +2543 €/d, on 664 days (2025-07-31..2027-07-01 with curves and books).
- The NEW book here equals the audit's NEW on every one of 15,936 common hours (max |Δq| 0, max |Δcp| 0).
- The frame's brief wind DA blend equals the v11 blend to 1e-13 MW.

Walk-forward γ (€/MWh per GW of revision):
- wind v11−v19 is −2.4 in 2025, then drifts to +0.3 by 2027-07.
- load v11−v19 is +8 → +2.
- solar v11−v19 is −2 → +0.2.
- The coefficients decay toward zero over the sample. The average |shift| is only 0.7–2.0 €/MWh.

Paired Δ = arm − NEW, €/day, k 0.02:

| arm | R2a 60 MW | R2b 60 MW | R3 180 MW | R3 H1 | R3 H2 | HIST all 664 d (t) | ex-top-5 | worst day | fresh 08-08+ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **P1 REV19** | +14 (0.12) | +152 (1.43) | −43 (−0.26) | −49 | −35 | +43 (0.57) | −12 | −15.0k | N/A |
| P2 REV03 | +178 (1.21) | +303 (1.61) | +373 (0.95) | +89 (0.27) | +740 (0.93) | +279 (**1.93**) | +109 (R3: −186) | −25.7k | N/A |
| F1 WREV19 | +63 | +91 | −97 (−0.86) | −67 | −135 (−1.10) | +24 (0.45) | −18 | −9.2k | N/A |
| F2 REV19h | −13 | +46 | −63 (−0.59) | −36 | −98 | −8 (−0.18) | −54 | −11.5k | N/A |

- R3 by month for P2: XI −1.4k, XII −0.3k, I −0.6k, II +0.2k, III +2.2k, IV +3.1k, V 0.0k, VI −0.5k, VII(1 d) −1.5k. For P1: XI −1.0k, XII +0.5k, I −0.3k, II −0.5k, III +0.5k, IV +0.8k, V −0.3k, VI −0.4k.
- k sensitivity, HIST t at 0.0087 / 0.02 / 0.028: P1 0.51 / 0.57 / 0.61, P2 1.89 / 1.93 / 1.96. The numbers are size-neutral: mean |q| is unchanged (42.1 vs 41.9 MW).

## 4. Verdict: KILL

- **The hypothesis is false as stated.** Before the gate, only three vintages exist (D-2 19:00, D-1 03:00, D-1 11:00), and the brief that every team gets *is* the latest one (v11). No later pre-gate snapshot exists for the crowd to miss. The midnight jump is mostly the vintage step from D-1's brief to D's v19 (corr 0.88), not the intra-D-1 revision (corr 0.24).
- **P1 REV19 (primary): KILL.** HIST t 0.57, R3 negative, ex5 < 0. Both pre-registered fixes are also KILL: F1 wind-only (R3 H2 t −1.10) and F2 half-γ (t −0.18).
- **P2 REV03 is a near miss, so KILL by the pre-registered rule.** HIST t is 1.93 (< 2). The R3 gain comes from March–April only (R3 ex-top-5 −186), and the worst day is −25.7k.
  - It would be worth at most about +0.3k/day against a +41.8k/day book.
  - The live v2 already carries this exact revision (`{tech}_rev = blend(v11) − blend(v03)`, `bot/_v2_core.EXTRA_COLS`) whenever the bot's forecast feed is up. The audit re-clear builds R_hat without extras, so part of this small Δ is probably already in the live book.
- **No fresh test is possible.** There is no vintage data for 08-08+ without a game-API call. Any future revisit needs the live bot to log `get_forecasts` per day, which is a bot change and not part of this research.
- No live change is recommended.

## 5. Addendum 2026-11-29: fresh-data check on the read-only mirror (sf.krejzac.cz)

Re-checked whether the mirror now exposes vintages for the fresh holdout (delivery 2027-08-08+). Cached under `data/rev_timing/mirror/`.
- `api/agent/v1/schema`: no issue-time, `create_date` or vintage field. `history_revision` is described as release provenance only.
- `api/weather` (e.g. 2027-10-10..11): one value per provider and hour (`forecasters[4]`, `da_view`, realised). No issue time.
- `api/agent/v1/rounds/{id}` (2027-10-10): one `brief.outlook`, `history_revision` 0. This is the v11 snapshot (§1).
- `rounds/r3/analysis` csv (`data/mirror/r3.csv`, 2026-11-23..2027-12-11, 9216 h): `history_revision` is 0 on every row. `forecasts.<tech>.forecasters_mw` is the single gate snapshot.
- Vintage caches on disk end at 2027-07-01 (`sf-cleanroom/data/live/forecasts.parquet`). `data/live_forecasts/live_runs.parquet` ends at 2026-02-18. The live bot fetches all three runs (`feeds 3456` = 12 series × 96 quarter-hours × 3 runs in `runs/live/bot.jsonl`), but it does not log the values.

Conclusion: the fresh holdout still cannot be built from allowed sources, so the verdict stays **KILL** (P2 REV03 near miss, HIST t 1.93). The cheapest way to revisit is a future bot-side log of per-run forecasts. That is a bot change, so it needs the user's OK and is not done here.
