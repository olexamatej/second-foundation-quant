# sf60_diag/overlays: which v2rs component caused the bad 60 MW days? (angle A, 2026-11-28)

**Verdict: none of the overlays did.** On the bad days the core v2r signal pointed the wrong way, and the overlays
changed almost nothing. Keep thermal-nuc and +20. Wind-level is marginally negative on live (see below); turn it off
only if another check agrees. Confidence: high that the overlays didn't cause the bad days, low on the wind sign.

Decision rule: this was written after the results, so it is **not pre-registered**. Read the numbers as diagnosis,
not as gate evidence.

## Method (`decompose.py`, no bot code run, nothing written outside this folder)

The v2rs ladder prices are p = (D̂ + b) + sgn·(|Ŝ'| − 2K(i−½)qF/m + off). From the passive tranche nearest the money,
the bot's own D̂ (`runs/live/v2rd_dhat.jsonl`) and b = 7-day mean(DA − D̂), the script inverts the **exact live Ŝ'**
for each of the 720 hours on 60 MW days. Where FUEL_LIMITS rewrote a limit, it uses the base limit from
`fuel_anchor.json`. The recovered Ŝ' reproduces the logged side on >99 % of hours (the script asserts this).

The remaining pieces come from the bot's own stores: Ŝ_v2r from `v2rb_shat.jsonl` plus the seed, and the drift shift
from `bot/_v2rb_core.shift` (pure). Then overlay O = Ŝ' − Ŝ_v2r − shift. Wind is O's per-day median (a single scalar
per day); thermal is the hour-varying remainder.

**Settlement is APPROX.** Live-day curves were not available locally, and the MetaCentrum workers were offline.
A variant whose Ŝ flips an hour gets −(logged PnL of that hour). Unflipped hours keep their logged PnL. Fuel and
+20 are re-settled with fill iff DA crosses the limit. No K grid was run. Any error in b lands in the wind estimate.

Inputs: read-only copies of the VM's `runs/live/{pnl,bot,v2rb_shat,v2rd_dhat}.jsonl` and `fuel_anchor.json` in
/tmp/sf60. Run with `.venv/bin/python research/sf60_diag/overlays/decompose.py /tmp/sf60`.
Per-hour output: `hours.csv`.

## Results (30 live 60 MW days, 2025-07-31..08-29; logged total +176,465 EUR)

| variant (Δ vs live, approx) | Δ total | t daily | days +/− | Δ without top-5 days |
|---|---|---|---|---|
| no thermal-nuc | 0 | – | 0/0 | 0 (non-zero on 16 h of 720, no side flips) |
| no wind-level | +29,326 | 2.37 | 11/2 | +3,313 |
| no wind, no thermal (= plain v2rs core) | +30,188 | 2.46 | 11/1 | +4,175 |
| no drift shift (keep overlays) | +8,930 | 0.44 | 8/6 | −21,718 |
| v2r only (no shift, no overlays) | +41,440 | 2.24 | 12/6 | +2,055 |
| no FUEL_LIMITS (already off since c8a9c04) | +4,186 | 0.25 | | |
| no +20 aggression (passive half at full q) | +5,397 | 0.13 | 11/16 | −48,465 |

**Bad days.** On 08-16, 08-19, 08-24 and 08-26 (−47k, −50k, −73k, −49k), every overlay together changed between
−3.6k and +11k. The core Ŝ_v2r + shift had a hit rate of 0.17–0.29 on those days. Its mean Ŝ_v2r had the opposite
sign to the realised mean spread every time: +11.9 vs −42.8, +3.6 vs −71.5, −5.2 vs +58.8, −9.7 vs +55.8. These are
large surprises in the spread level that the structural model missed. Wind and thermal had nothing to do with them.

**Night hours** (0–5 and 20–23): −137k live. The core's hit rate there is only 0.42, against 0.39 with overlays. So
the night weakness is in the core model, at |Ŝ| ≈ 12 compared with 17 in the day hours.

**Wind-level.** Its live effect is a per-day level of about −1.2 EUR/MWh, reaching −9.7 on 08-06 and −9.6 on 08-22.
Its +29k cost is concentrated: 08-11 accounts for +9.0k and 08-06 for +7.1k. Dropping the top-5 days leaves +3.3k,
so it fails the robustness rule both ways. It was enabled on 23 live dev days only (0360066, t 2.77) and has no
history sign check on record.

## Not done

There was no full-history K-grid gate (0.0087/0.02/0.028). Local evals are forbidden and the MetaCentrum queue had
no online workers. thermal-nuc's own history evidence is in d8beb44: 550 d at 60 MW +713/d (t 3.00) and at 180 MW
+2,190/d (t 3.43).
