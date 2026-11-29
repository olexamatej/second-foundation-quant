# Deep audit, round 3: what do we actually have?

## Context
SF hackathon. This is a live synthetic DA power auction with 21 teams. 1 round is 1 sim day. The cap is 180 MW from 03:00 UTC until 07:00 UTC.
- Repo: /home/dev/projects/personal/second-foundation-quant. Run scripts with `.venv/bin/python` from the repo root.
- Live book: `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60`, in `bot/strategy.py`. QMAX_MW=60 was deployed at 02:03 UTC on the user's yes.

## Material (read ALL of it, in `research/deep_audit/`)
- `collect_C*.md`: 10 collector dossiers. They contain many secondhand numbers.
- `reason_R1_opus.md` … `reason_R5_gemini.md`: 5 reasoner reports. Some of their claims were later refuted.
- `r2verify_R2V1..R2V7.md`: R2-only re-clear verification. This is the strongest evidence. Scripts are in `r2v_*/`.
- `BRIEF_r2verify.md`: the protocol the verifiers followed.

Two corrections from the parent are already known:
- R5's "churn explains most of the gap" is cherry-picked. Its omitted windows add up to −646k, and the same book swung from +209k to −413k. A realistic churn cost is 100–250k.
- R1's "negative |Ŝ| 5–15 bucket" does not hold on the traded hours (R2V7).

## Rules
- READ-ONLY with respect to the live system. Do NOT edit `bot/`, do NOT touch systemd/sf-bot, do NOT commit, and do NOT write to note-mcp.
- Put scratch work under `/tmp/r3_<ID>/`. Write your output to `research/deep_audit/round3_<ID>.md`, incrementally, with the headline first.
- Be quantitative. Mark each number REPLAY (live-curve re-clear), FILLS, PROXY, or RELAY (copied from another report). Disagree when the data says so.
- Time budget is about 30 minutes.
