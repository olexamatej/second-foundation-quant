# Shared Research Board (`NOTES.md`)

> **Rule:** Append-only! Add short, dated, signed findings with `cat >> NOTES.md <<'EOF'` whenever you discover a verified data fact, oracle headroom number, or benchmark milestone.
> **Never overwrite** this file. Re-read the tail before starting any new task so parallel humans and agents never duplicate work.

---

## 0. Verified Competition Contract (Fill at Hour 0:00–0:30)

- **Archetype:** TBD
- **Data type (real / live / synthetic):** TBD (verify in Phase 1)
- **Objective formula:** TBD
- **Fees / penalties / hard caps / latency:** TBD
- **Current best verified baseline:** TBD (`score = ...`, submission ID `...`)

---

## 1. Forensics & Data Facts (Phase 1)

<!-- Example:
### [dynamics | 01:10] Volatility signature & regimes
- VR(10s) = 1.18, VR(60s) = 0.84 -> short-horizon persistence, 30-60s partial reversion.
- No deterministic µs bot clocks found (real crypto tape). Pivoting to regime + lead-lag.
- Evidence: `research/forensics/dynamics/README.md`
-->

---

## 2. Oracle Headroom & Banned Low-ROI Lanes (Phase 2)

<!-- Example:
### [oracles | 02:25] Aspect headroom on baseline v1
- True regime: +0.8% -> BANNED (already near optimal)
- True 5s direction: +42% -> TOP PRIORITY
- Relaxed turnover cost / deadband: +19% -> TOP PRIORITY
- Evidence: `research/oracles/HEADROOM.md`
-->

---

## 3. Strategy Milestones & Decisions (Phase 3–4)

<!-- Example:
### [alice/opus | 04:40] Candidate v2 — regime-off passive + deadband
- CV score: +14.2% vs v1 (wins 9/10 folds, worst fold improved -4.1k -> -0.9k).
- Leave-one-out confirmed both components positive. Flagged in `strategies/v2.py`.
-->
