# sf60_diag / rivals: how the leaders beat us in the 60 MW phase (angle D)

Read-only. Data: `fetch.sh` (GET `dashboard/api/agent/v1/teams?days=all`, fetched 2026-11-28 23:18 UTC). It holds every team's published daily PnL plus per-day `full_sell_eur`, `hourly_bias_eur`, `oracle_eur` and `regime`. Coverage: 35 complete 60 MW days (2025-07-31..2025-09-03) and 211 20 MW days. Run `uv run python -I an.py`; the full output is in `out.txt`. `bot/` was not touched. Published PnL is evidence for hypotheses only (AGENTS rule 2), not gate evidence.

## Standings (as of 09-03, API)
aLLMonds 1275k · Els 1149k · gex 1128k · Gaians 1049k · fritézované opice 979k · **us 970k (#6)**. The gap to #3 is 159k. On the leaderboard at 08-29 we were at 1037k; we lost another ~67k over 08-30..09-03.

## 60 MW per-day stats (EUR/day)
| team | mean | sd | hit | corr w/ us | their mean on our bottom-third days (ours −41.9k) | share of those days they beat us | β full-sell | β hourly-bias | mean60/mean20 |
|---|---|---|---|---|---|---|---|---|---|
| aLLMonds | 11.5k | 42k | .54 | .49 | −1.2k | .75 | −.12 | .16 | 2.8 |
| Els | 9.0k | 34k | .57 | .73 | −14.7k | .83 | −.27 | .22 | 2.3 |
| gex | 10.8k | 40k | .51 | .68 | −17.0k | .58 | −.33 | .26 | 3.0 |
| Gaians | 10.0k | 37k | .57 | .66 | −15.6k | .75 | −.07 | .57 | 3.0 |
| fritéz. | 10.5k | 38k | .54 | .73 | −17.5k | .83 | −.34 | .18 | 3.7 |
| **us** | **2.0k** | 40k | .51 | 1 | −41.9k | – | −.33 | −.03 | **0.46** |

Over the 35 days the gap (rival − us) is +246k to +333k. It comes almost entirely from the **one-sided** days: on one_sided_buy days rivals gained +157k to +295k on us, on one_sided_sell days +62k to +227k. On mixed days we are *better* by 49k–90k.

## Reading
1. **Not smaller size.** Rivals' sd (34–42k) equals ours (40k), and their vol scaled ×2.3–3.0 from 20 MW, like ours (×3.2). They took the same risk. Our mean fell to 0.46× our 20 MW mean while theirs scaled ~×3.
2. **Same tilt, better timing.** β to the full-sell benchmark is the same, ≈ −0.3 (a net buy tilt), for us, gex and fritéz. The difference is in which days they are one-sided. We were near **full-wrong** on 08-16 (−47k), 08-19 (−50k), 08-24 (−73k while aLLMonds made +77k), 08-26 (−49k) and 08-31 (−41k). On our bad days rivals were mostly flat to −15k, not opposite. aLLMonds is the exception: it is ~flat on our bad days (corr .49). It is the most independent signal; 08-11 it lost −94k while the crowd won +60k.
3. **Crowd days are a wash.** 08-03/04/09/15/29 (crowd full buy, win) and 08-12/30/09-02 (crowd full buy on a sell day, lose) show us bit-identical to the crowd. The lag-1 day-side bet is shared and cancels in rank.
4. **Gaians** loads on the hourly profile (β hbias .57, Pastikari .45); the others are day-side traders. Hypothesis: the leaders refuse to go against the regime on one-sided days, where our fundamental Ŝ goes contrarian and is right only on mixed days. That points to the `angle A/B` work on Ŝ against the regime. It is not a rival-copy rule.

## What we need at 180 MW (`an.py` projection)
- Remaining: 445 rounds at 60 MW + 720 at 180 MW ≈ 2,605 60 MW-equivalent days. The 159k gap to #3 is **+61 EUR/60 MW-day (+183 EUR/180 MW-day)**. The sd of the total us-vs-#3 diff is ~2.7M. **The current gap is irrelevant; per-MW edge decides.**
- The observed drift is −8.8k/day vs #3 at 60 MW. If it persists at ×3, that is −19M over the 180 MW phase: no chance.
- Equal-skill null (each top-10 team demeaned to a common mean, joint day bootstrap, vols and correlations kept): P(top3) is 0.30 at equal edge, 0.78 at +1k/60 MW-day, 0.03 at −1k and 0 at −3k. P(top3) is a steep function of edge.
- Variance vs mean: at equal edge, cutting our 180 MW size to ×2 (vs rivals' ×3) drops P(top3) from 0.29 to ~0, because it gives up the field's positive mean. Larger size than the cap is not available, and own impact makes extra size worse per MW. **Variance-seeking does not help. Restoring mean edge on one-sided days does.**

Caveats: there are only 35 60 MW days, regime-heavy (11 buy / 6 sell / 18 mixed). Linear ×3 scaling ignores crowd impact at 180 MW. The full 180 MW crowd-flow risk is in `research/rivals_live/REPORT.md` §4.1.
