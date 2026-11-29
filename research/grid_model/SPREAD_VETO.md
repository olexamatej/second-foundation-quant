# Using the clean price forecasts to screen production orders

## Registered decision

Use the frozen clean settlement forecast minus the frozen clean day-ahead forecast as a second opinion on the trading direction. Keep each production order if the projected spread has its side's sign and skip it otherwise. Preserve every retained limit and volume. No fitted threshold. Compare the native e2fc631 selector and this one change against the same accepted books and original curves. The first 91 days (December 13, 2026 to March 13, 2027) are a development diagnostic. At registration the open product date was May 23, 2027. Reserve all 70 subsequent settled dates from March 14 through May 22 inclusive as a forward test. Score both even if development fails. A trading change needs the project's deployment gates including paired t ≥ 2.5 against production, gains surviving the top five days and the impact and historical checks. Keep research and production separate until those gates pass.

Before either trading result, register a second test of calibration. Fit actual settlement minus auction price from the clean spread and the deviation of each hour's predicted auction price from the same day's predicted mean, with an intercept. Use expanding least squares on complete prior 180 MW days that have ended by the gate and are at least D−2. Fall back to the uncalibrated spread until the fit is identified. Use only the fitted spread's sign to screen original orders. This tests whether the price estimate's daily shape helps choose positions. Compare the calibrated rule with both original production and the raw screen. The two research rules share a forward window.

Test one additional independently frozen feature in the calibrated screen, the forecast fossil-offer quantity minus its daily mean. It represents the within-day shape of offered fossil MW. Compare its incremental contribution directly against the otherwise identical calibrated screen and against native production. Three related screens share the same seventy new dates.

Team master advanced to a two-sided market maker (de3ad40) after the e2fc631 baseline was frozen. Before viewing the forward result, repeat the same three screens on the actual orders submitted on each fresh day. Re-clear both sides and require the unchanged book to reproduce recorded PnL. This comparison measures the mix of versions that played those dates. It does not identify the effect for de3ad40 alone.

## Candidate components

The clean auction model reprices mature auction curves. On the earlier 91 days at 180 MW it cut auction price MAE to 7.08 from 16.71 EUR/MWh, while the isolated limit-price substitution on the e2fc631 night book gained 49 EUR/day (paired t 0.38). On a different 107-day test, the clean settlement forecast had lower MAE than the pinned production forecast (40.50 versus 45.95 EUR/MWh). Combining two good price forecasts can still yield a weak estimate of their difference because the errors may move together or offset. [Auction comparison](r3_auction.json) · [Settlement comparison](PRODUCTION_GAPS.md) · [Prior price-only experiment](night_r3_clean_da.json)

The separately modelled solar displacement of fossil offers also transferred across offer-price cutoffs. On 131 confirmation days the solar input lowered the error on fossil-offer volume by 1,246 MW relative to the same model with its other controls, paired t 12.70. This measures gross eligible auction offers. Plant-level fuel burn and incremental trading profit are different targets. [Controlled solar ablation](solar_displacement.json)

## Forward decision

Keep the three order filters out of production. All 70 days and all 1,680 products passed the audit. The table gives EUR/day relative to keeping every original order at incremental RT K = 0.02. Trimming removes five days from each end of the paired differences. [Frozen selector](spread_veto_forward.json) · [As-played books](spread_veto_as_played.json)

| Order filter | Frozen night book | As played | As played, paired t | As played, both tails trimmed |
|---|---:|---:|---:|---:|
| Raw clean spread | −1,012 | −56 | −0.05 | +582 |
| Calibrated spread | −2,891 | −1,918 | −2.03 | −1,476 |
| Calibration plus fossil offers | −2,940 | −1,729 | −1.84 | −1,258 |

On the earlier 91 days the respective differences against the frozen selector were −9,233, −5,192 and −4,931 EUR/day. The smaller development losses after calibration did not carry forward. Adding fossil offers gained 189 EUR/day relative to plain calibration on the submitted books (t 0.72), and lost 49 EUR/day on the frozen selector. Every original order-bearing hour in these 70 submitted books had a single side. This sample does not validate the subsequent two-sided market maker. [Development replay](spread_veto_development.json)

The uncalibrated spread correctly predicted the direction in 53.0% of hours, versus 48.0% after calibration and 48.8% with fossil offers. Their respective spread MAEs were 48.36, 48.82 and 48.84 EUR/MWh. The spread targets and labels matched across arms. Calibration supplied no improvement in direction or average absolute error. [Forecast-only runs](spread_skill_forward.json)
