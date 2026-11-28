# AGENTS.md — Quant Hackathon Operating Contract

> Drop this folder (`AGENTS.md`, `AGENT_IDEA_MENU.md`, `ANALYSIS_AND_INTERFACE_TEMPLATE.md`, `ANALYSIS_PROMPTS.md`, `NOTES.md`) into any new quant hackathon repo.
> Fill Section 1 from the actual rules/code before doing anything else.

## 0. External Quant Knowledge Base (Read-Only)

Curated quant concepts, playbooks, and past post-mortems live at `/home/metju/my-quant`.
Query via its stdlib CLI (never edit files inside `$KB`):

```bash
KB=/home/metju/my-quant
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" search "TOPIC" --scope wiki --limit 6
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" search "TOPIC" --scope hackathon --limit 6
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" read wiki/analyses/hackathon-archetypes-and-blindspots.md
```

Key KB pages:
- `wiki/analyses/hackathon-archetypes-and-blindspots.md` — 12 archetypes + comprehensive TL;DR catalog of techniques
- `wiki/concepts/market-forensics-and-regimes.md` — raw-data forensics + real-vs-synthetic branch gate
- `wiki/analyses/oracle-headroom-methodology.md` — PnL decomposition & single-aspect oracle headroom
- `wiki/concepts/state-space-and-censored-filtering.md` — Bayesian/Kalman filtering, no-cross clipping, outlier mixtures, velocity lag
- `wiki/concepts/payoff-and-constraint-optimization.md` — soft vs. hard caps, flat-penalty break-even math, coupled packages

---

## 1. Verified Competition Contract `[FILL IN FROM CODE/RULES]`

- **Archetype(s):** `[LOB Replay | Live Multi-Team | Multi-Asset / Stat-Arb | Cross-Sectional Factor | Time-Series / Tabular ML | Options / Vol | Futures / Basis | Auction | Optimal Execution | Event-Driven | Portfolio]`
- **Data type:** `[Real historical | Live exchange | Synthetic / Semi-synthetic — VERIFY EMPIRICALLY, NEVER ASSUME]`
- **Exact objective / scoring formula:** `[PnL | Sharpe | Calmar | Z-score with 0-floor | IC/RMSE | ...]`
- **Execution, fees & constraints:** `[Maker/taker fees & rebates, latency, tick/lot size, soft penalty bands vs. hard caps, terminal liquidation, rate limits, runtime/RAM/import whitelist]`
- **Validation split / private test:** `[Exact split boundaries; keep final holdout untouched]`
- **Submission pipeline:** `[Exact command/UI + deadline]`

---

## 2. How We Work (Core Engineering & Research Loop)

No rigid schedules and no paperwork bureaucracy — follow this scientific loop strictly:

1. **Verify mechanics + ship a trivial safe baseline first.**
   - Read the actual simulator/API/validator code (never guess from slides).
   - Run a **No-Trade / Flat control** and a **simple safe baseline** end-to-end through the real submission pipeline early.

2. **Analyze raw data BEFORE building complex strategies** (follow [ANALYSIS_AND_INTERFACE_TEMPLATE.md](ANALYSIS_AND_INTERFACE_TEMPLATE.md)).
   - Inspect data at its **finest resolution** before aggregating.
   - **Real-vs-Synthetic Branch Gate:** Explicitly test whether deterministic bot/generator artifacts exist (exact timing clocks, size spikes, depth shelves, iceberg refills, exact parity).
     - If YES → model/filter those mechanics explicitly.
     - If NO (noisy real market or live humans/bots) → **stop hunting for a generator immediately** and focus on horizon structure (Variance Ratio), regimes, cross-asset/nonlinear features, execution cost, and sizing.
   - Every analysis script must emit BOTH a compact `AGENT_REPORT.md` (for LLMs) and chart-ready JSON/CSV (for human visual inspection).

3. **Decompose PnL + run single-aspect oracles BEFORE tuning.**
   - Split baseline PnL into `Entry/Spread Edge + Holding/Inventory Carry − Fees − Penalties + Terminal Markout`, plus natural regimes and worst losing windows/events.
   - Run **isolated single-aspect oracles** (NEVER inside submission files!) swapping ONE input at a time with ground truth (`true level`, `true move at horizon h`, `true velocity`, `true regime`, `true tail event`, `relaxed cap/cost/latency`).
   - Record the ranked Headroom Table in `NOTES.md`. **Stop working on any component with tiny (<5%) headroom.**

4. **Attack big bottlenecks with structural ideas from [AGENT_IDEA_MENU.md](AGENT_IDEA_MENU.md).**
   - **No incremental-diff tunnel vision:** Do not burn iterations nudging thresholds by ±10%. When progress stalls, spin up a **clean-slate candidate** from scratch using only verified data facts and the headroom table (without reading stale incumbent code).
   - **Test coupled packages together:** High-EV mechanics (e.g., soft-penalty breach, jump sniping, regime flip) require `armed condition + confirmation + conviction sizing + dedicated exit/unwind` as one unit. Never test one broken piece in isolation and declare the mechanism "dead". Record exact failure scope (`"failed WITH parent X and trigger Y"`), never universal bans.
   - **No qualitative risk-aversion:** Never dismiss soft penalties, regime shutdowns, or asymmetric bets by gut feel. Compute exact break-even EV (`gross_edge − penalty − exit_slippage`) from data first, then test a guarded prototype.

5. **Validate honestly & stress-test before shipping.**
   - Every new mechanic sits behind a `PARAMS` flag whose default (`off`) reproduces the baseline **bit-for-bit**.
   - Check: **disabled control parity**, **reversal/placebo test** (flipping sign or delaying signal must lose!), **parameter plateau** (±30% neighbors still gain), **regime/window win-rate**, and **leave-one-out ablation** on the final stack.
   - Match statistics to event frequency: use chronological CV / paired block deltas for frequent alpha, and per-event scorecards (mean, median, worst-case) for rare jumps/events. Do NOT discard genuine rare-event edge because a tiny block t-test is underpowered, and do NOT trust a gain coming from 1 lucky outlier without checking robustness.
   - Stress-test edge cases before submitting: empty/1-sided book, NaN/missing ticks, zero volume, sign-mirrored tape, 2× volatility, strict in-flight/pending-cancel/rejected-modify accounting, sandbox import whitelist, runtime budget.

---

## 3. Lightweight Coordination & Hygiene

- **Shared board: `NOTES.md` (append-only).** Append short signed findings (`cat >> NOTES.md`) with exact numbers and file paths whenever you confirm a data fact, oracle headroom number, or benchmark result. Read the tail of `NOTES.md` before starting any new task to avoid duplicate work.
- **Experiment log: `results.jsonl` (append-only).** Every evaluation run appends one JSON line (`tag, file, params, score, total_pnl, regime_splits, max_dd, penalty, wins`) — no heavy ceremony, no catalog locks, no 300-commit/hr churn.
- **Keep one subfolder per research lane** (`research/<lane>/`); keep submission candidates clean, standalone, and self-contained.
- **Commit working milestones periodically** (clean Conventional Commits); never leave the best candidate uncommitted or untested near the deadline.
