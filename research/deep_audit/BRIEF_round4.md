# Round 4: new ideas, tested on CURRENT data

## Context
This is the SF hackathon, a live synthetic DA power auction with 21 teams. One round is one sim day, and a round passes roughly every 30 s.
- Cap: 60 MW until 03:00 UTC today, then 180 MW.
- Live book: `bot/strategy.py`, currently `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60-hb14`.
  - QMAX_MW = 60 clamps every product at 60 MW, including under the 180 MW cap.
  - HB14 prices each product's limit off a per-UTC-hour 14-day bias of DA − D̂. It was deployed at 02:23 UTC with t 3.9 on the live re-clear. See `research/sf_r8_hf/README.md`.
- Repo: /home/dev/projects/personal/second-foundation-quant. Run everything with `.venv/bin/python -I` from the repo root.

## What the audit concluded (read `research/deep_audit/round3_N1.md`, `round3_N2.md`, `round3_N3.md`)
- Ŝ (the fundamentals signal) did not decay. Our edge is lost to a crowd tax: all teams trade the same public direction and push the DA against themselves. The realised spread is about 0.3·Ŝ.
- Direction ideas against the crowd are refuted: contrarian, copying leaders, Ŝ_eff = Ŝ − c·net_hat, and bucket gating.
- Crowd-based sizing ideas (4A3, b3, β) are weak, with t ≈ 1. They are being tested out of sample elsewhere, so do not redo them.
- **The one strong recent win came from EXECUTION, not direction: HB14, at +2.35k/day and t 3.9.** On direction we compete with 20 teams. On fills, limit prices and timing we compete much less. Search there.

## Do not duplicate (other threads are on these)
- Meta-sizing on direction-disagreement days.
- Diagnosis of the Ŝ daily-slope break.
- Refitting v2 on live data.
- OOS of 4A3, weekend lag1, β=0.10 and Q180 (`round3_OOS.md`).

## DATA — use the newest available
Raw data is extended by GET-only fetches (runner: `research/deep_audit/r3_ext/fetch_all.sh`, throttled to 1 request/s; another copy is running right now):
- curves in `data/orders_decode/curves`;
- round data in `/tmp/sfrefit_nh/rd_*.json`;
- feeds in `data/live_forecasts`;
- our logged books in `runs/live/pnl.jsonl`;
- all-teams data in `data/krejzac` (refresh with `research/krejzac/fetch.py`).

Rules for the data:
- Do NOT run your own concurrent fetch against the game API. The live bot shares the rate limit. If you need newer days at the end, rerun `fetch_all.sh` once, alone.
- Build the re-clear frame from `research/sf_r5_nh/{recompute.py, build_net.py, prep.py}`. Copy them into your own folder and write outputs there.
  - `recompute.py` takes the end date as argv[1].
  - `prep.py` hardcodes H13 from 2026-01-26.
  - If `research/deep_audit/r3_OOS/` already has an extended `hours_base`, you may reuse it read-only.
- The HB14 re-clear implementation is in `research/sf_r8_hf/reclear.py` and `common.py`. **The baseline is the live book WITH HB14, at QMAX 60.** Report results at book cap 60 and also at 180.

## Protocol (pre-register, then test)
1. Before computing any PnL for your candidates, write them into your report with frozen parameters, at most 4 of them.
2. Tuning window: 2025-07-31..2026-04-25. **Holdout: 2026-04-26..latest**, which nobody has tuned on. Report both, with the holdout separately.
3. For each candidate report:
   - paired daily Δ vs the baseline, re-cleared PnL with K_self 0.0195;
   - HAC t, ex-top-5, the share of days with Δ>0, and the sign per month.
4. Pass rule: in-sample t ≥ 2, AND holdout same sign with t ≥ 1.5, AND ex-top-5 > 0 in both windows.
5. Grade every number as REPLAY, FILLS, PROXY or RELAY.

## Rules
- READ-ONLY toward live. No edits under `bot/`, no systemd/sf-bot, no commits, no note-mcp.
- Scratch goes in `/tmp/r4_<ID>/`. Scripts go in `research/deep_audit/r4_<ID>/`. The report is `research/deep_audit/round4_<ID>.md`, written incrementally with the headline first.
- Last line: one verdict per candidate, either DEPLOY-CANDIDATE, SHADOW or NOTHING.
- Budget: about 45 minutes.
