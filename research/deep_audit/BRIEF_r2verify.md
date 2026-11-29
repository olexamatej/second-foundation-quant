# R2 verification: shared brief

## Goal
Test the most promising candidate changes ONLY on Round 2 data: sim dates 2025-07-31 onward, the 60 MW era, which is the regime we trade in.

Until now almost everything was tuned and validated on 2023–24 history (zero teams, no crowd) or on the 20 MW window. Treat this as a search for fixes that work on R2, not as a KILL gate. If a candidate fails, look for the nearest variant that works and say how strong it is.

## Repo and data
Repo: /home/dev/projects/personal/second-foundation-quant. Run scripts with `.venv/bin/python` from the repo root.

- **Live curves with re-clear:** `bot/impact.clear_with_order`, run on the captured curves.
  - Cache: `research/scripts/live_impact/cache_feeds`, covering 2025-01-01..2026-04-07. Use 2025-07-31 onward.
  - Example re-clear harnesses to copy from: `research/sf_r2_tl/`, `research/sf_r5_nh/`, `research/sf_r6_180/check.py`.
- **All-team data:** `data/krejzac/`, per-day and hourly for all 21 teams, through about 2026-06-26. It is documented in `research/deep_audit/collect_C10_allteams.md`. Refresh with `.venv/bin/python research/krejzac/fetch.py` if you need newer days.
- **Our live fills:** `runs/live/pnl.jsonl`.
- **Context dossier:** `research/deep_audit/collect_C*.md`. Read C1, C3, C7 and C9 at minimum.

## Baseline
The baseline is the current live book, `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`, as in `bot/strategy.py`, at a 60 MW cap. Also report results at 180 MW, because the cap switches to 180 at 03:00 UTC.

## Protocol for each candidate
1. **Paired daily Δ against the baseline**, measured as re-cleared PnL in EUR (K 0.0195 own-impact convention as in the existing harnesses).
   - Report mean €/day, HAC (Newey-West) t, total, and Δ excluding the top-5 days.
   - Report the share of days where Δ > 0.
2. **Split R2 into sub-blocks:** Aug–Oct 2025, Nov 2025–Jan 2026, Feb–Apr 2026, and May–Jun 2026 if the data reaches it. A candidate is credible only if the sign is the same in most blocks.
3. **Report the tier.**
   - Tier A: history paired t ≥ 2, AND live not worse, AND ex-top-5 > 0. Use history numbers already in the repo if they exist; do not re-run 550-day history unless it is cheap.
   - Tier B: same sign on history and live, with z = (t_h + t_l)/√2 ≥ 2.
   - **New, primary:** R2-only verdict, meaning t ≥ 2 on R2 with the same sign in ≥ 3/4 blocks.
4. **Count variants.** State how many variants you tried, so a Bonferroni-ish discount can be applied.

## Rules
- READ-ONLY with respect to the live system. Do NOT edit `bot/`, do NOT touch systemd or sf-bot, do NOT commit, and do NOT write to note-mcp.
- Put scratch files under `/tmp/r2v_<ID>/` and scripts under `research/deep_audit/r2v_<ID>/`.
- Write the result to `research/deep_audit/r2verify_<ID>.md`. Write it incrementally, starting with a headline table, so partial results survive.
- **Time budget is about 40 minutes. The first usable table must exist within 20 minutes.**
- Be precise about data provenance. Mark each number REPLAY (re-clear), FILLS (pnl.jsonl) or PROXY.
- The last line of the file must be a one-line verdict per candidate, using one of: DEPLOY-CANDIDATE / SHADOW / NOTHING.
