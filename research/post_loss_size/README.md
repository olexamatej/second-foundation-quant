# One-day size cut after a large settled loss

Freeze the rule before scoring. For a delivery on D, scale each recorded order to 75% of its original quantity if the team's D−2 result is at or below −€34,951.02 (rounded display value for the pre-180 MW 60 MW decile, use −34951.016939045505 in code). Preserve order limits, floor changed quantities to the lot size, and omit orders below the original minimum. A complete matching D−2 result must have been seen by the indexer before the first capture of D's opening brief. Also require the D−2 products to have ended by D's original simulated gate. Leave orders at full size when evidence is missing. Keep other participants' orders fixed.

Use the official submitted order and released curve archive for 180 MW, November 23, 2026 through October 17, 2027 simulated UTC delivery days. Demand baseline receipt parity. Re-clear at settlement-impact K = 0.0087, 0.02 and 0.028 EUR/MWh per MW, with K = 0.02 primary. Expect a gain on the triggered days if the bad regime survives through the first gate where it is observable. Consider further validation only with a positive paired delta at all three K, positive primary delta after dropping the five best days, and a midpoint harness dev PASS without NOISE. Treat timing gaps as missing coverage. The observed order books span multiple deployed versions, and the frozen rule has already been motivated using PnL overlapping this period. Even a favorable result requires fresh evidence.

## Conditional timing diagnostic

The strict timestamp screen found zero qualifying triggers captured before the opening brief. For the separately labeled timing diagnostic, admit a matching release captured within one second after the opening and retain the same loss and sizing rule. This estimates the auction effect conditional on the result becoming usable at opening. Index observation order does not establish when the organizer first made it visible, so this cannot qualify the policy to ship. The timing window follows the existing same-poll convention in [the archived findings](../../docs/FINDINGS_ARCHIVE.md).

## Result

The original book matched the recorded auction and receipts on all 329 delivery days. The default-off replay returned IDENTICAL. The index saw each of the 27 qualifying losses 0.06–0.61 seconds after the relevant opening brief. None passed the strict pre-opening timestamp screen. The estimates below are conditional on those losses being visible in time. They use the original loss receipts to select dates and estimate one-session interventions on the recorded books.

| Settlement impact K (EUR/MWh per MW) | Total Δ | Δ per delivery day | Δ per triggered day | Δ per triggered day excluding five best |
|---:|---:|---:|---:|---:|
| 0.0087 | +€142,216 | +€432 | +€5,267 | −€875 |
| 0.0200 | +€149,414 | +€454 | +€5,534 | −€661 |
| 0.0280 | +€154,509 | +€470 | +€5,723 | −€510 |

At the midpoint, mean PnL went from €5,667 to €6,121 per delivery day. Annualized daily Sharpe rose from 2.39 to 2.69, and maximum drawdown fell from €629k to €548k. The rule improved 18 dates and worsened nine, with eight positive, one negative and three flat months. The five largest gains account for €164k. The change is negative at every impact setting after those gains are excluded.

```text
GATE[dev]: FAIL vs 20261129T055452Z_dev_post_loss_d2_size_75_6b80cb | raw_Δ=+454.1448 | trimmed_Δ=+0.0000 | boot_p5=-153.1383 | DM(lag=5) p=0.1512 | risk_adj_Δ=+1378.9507 | tail_Δ=+5800.9366 | cvar_ok=True(info)
VERDICT: t=1.44 vs req=1.65 (deflate n=1) | shrink_Δ=+83.0807 (tried #2) | MDE=784.5769  <- NOISE: t below required, do not chase
```

**KILL this fixed rule on the conditional replay.** Its gains fail the dev gate and disappear after excluding the best five days. The strict variant remains untested financially due to timing coverage.

Run IDs for K = 0.0087 / 0.02 / 0.028 are `20261129T055510Z_dev_post_loss_d2_size_75_82bffb`, `20261129T055508Z_dev_post_loss_d2_size_75_ee2d24` and `20261129T055510Z_dev_post_loss_d2_size_75_2d606c`, respectively.

To reproduce using the existing local official archive and the mirror, run `.venv/bin/python -m research.post_loss_size.replay --output <new-output-directory> --audit-only`. Score the timing diagnostic with the same directory and `--conditional-timing` in place of `--audit-only`. Omit both timing flags for the strict run and use a separate output directory with the same `timing.json` to preserve both result files.
