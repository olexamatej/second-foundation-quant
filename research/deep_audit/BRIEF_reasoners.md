# Deep audit — brief for reasoners

## Context
Second Foundation quant hackathon is a live synthetic day-ahead power auction.
- **Schedule:** 20:00–08:00 CET, 28–29 Nov 2026. That is about 1411 rounds, and each round is one simulated delivery day.
- **Caps** (per product and side): 20 MW until 23:00 UTC, 60 MW until 03:00 UTC, then 180 MW until 07:00 UTC.
- **Score:** total cumulative PnL. PnL = signed filled MWh × (realised − DA).
- **Field:** 21 teams. Their orders enter the DA curves and move the clearing price.
- **History data:** 2023–24, a ZERO-TEAM baseline.

Repo: /home/dev/projects/personal/second-foundation-quant. Live strategy: `bot/strategy.py`. Rules: `kit/02_game-description.md`, `kit/05_data-reference.md`.

## Dossier (read ALL of it first)
`research/deep_audit/collect_C*.md`. These are 10 collector reports from Sonnet agents:
- C1, C2, C3, C4, C5 — the agent threads and their sub-agents
- C6 — repo research ledger
- C7 — live numbers (may still be arriving; read it if present)
- C8 — rules, levers and feed usage
- C9 — evaluation machinery
- C10 — all-team data

The collectors relayed numbers, many of them secondhand, so verify where it matters. Raw data you may query (read-only):
- `data/krejzac/` — all-team per-day and hourly data (see C10)
- `runs/live/*.jsonl`
- `research/*`

Run scripts with `.venv/bin/python` from the repo root, and keep scratch files under `/tmp/<your-id>/`.

## Headline facts the collectors found (verify, don't trust)
- **Rank collapse:** we were #1 of 21 at 20 MW (t≈4.9) and are #13 at 60 MW (t≈1.0). Rank is now 7–8 overall: about 1.5M EUR against 2.5–2.7M for the leader.
- **Direction is a coin flip at 60 MW:** our net side matches the day's sign on 51% of days, against 62% at 20 MW. On wrong days we lose 2.5× what the leaders lose.
- **Gap concentration:** wind-driven days carry about 92% of the gap to the top-5.
- **Oracle capture:** 3.6% for us against 7.9% for the leaders at 60 MW. At 20 MW we captured 20%.
- **Crowd:** the crowd trades our signal (corr 0.69–0.81 with Ŝ). It scaled ×3.36 when the cap went from 20 to 60 MW, and the Ŝ slope halved over the same step. Two estimates of the crowd's impact on our edge contradict each other: K≈0 against −0.029. The reason is collinearity.
- **Research volume:** about 78 KILL, 23 HOLD and 11 PASS. Most of them were tested on proxy books or the no-extras replay. Nothing crowd-related can pass a history test, because history has no crowd.
- **Evaluation gaps:** none of the evaluation engines models how other teams react to our book. There is no captured 180 MW day.
- **Process churn:** at least 6 hot-swaps in an hour. Fuel, wind and solar were each flipped on and off. Night-off was deployed against its own test tiers.
- **Pending decision:** cap at 60 MW (Qmax 60) for the 180 MW phase, or use the full 180. This is open and needs the user's yes.

## Your task
Write a deep, honest, independent analysis to `research/deep_audit/reason_<YOUR_ID>.md`. Answer:
1. **State:** where we truly are and why. Give the root cause of the 20→60 MW collapse, ranking the competing explanations with evidence.
2. **Local optimum?** Is the whole Ŝ-structural-forecast + overlay-tweaking programme a local optimum? What fundamentally different approaches are on the table, given the rules and data?
3. **Blind spots:** what are we not looking at? Consider unused levers and feeds, game-theoretic aspects, and what the leaders know.
4. **Evaluation errors:** what are we evaluating wrongly? Cover the test design, the tiers, proxy vs re-clear, history without crowd, multiple testing, and the unit of out-of-sample testing.
5. **Recommendations.** Split them into:
   - (a) the next 1 hour before the 180 MW switch, including a clear position on Qmax 60 vs 180, with expected value and risk reasoning;
   - (b) the 180 MW phase itself (03:00–07:00 UTC, about 480+ rounds), including what to monitor and what triggers a change;
   - (c) process changes.

   For each recommendation give the expected impact, confidence, and how to validate it quickly on the data we have.
6. **What we got right:** don't throw it away.

## Rules
- Read-only. Do NOT edit `bot/`, do NOT touch systemd services, do NOT commit, and do NOT write to note-mcp. Write only your output file.
- Be quantitative and cite file paths. Where you run a quick check on the data to support a claim, include the numbers and script path.
- Disagree with the collectors when the data says so.
- Time budget is about 30 minutes. A finished, sharp report beats an exhaustive unfinished one, so write the file incrementally.
