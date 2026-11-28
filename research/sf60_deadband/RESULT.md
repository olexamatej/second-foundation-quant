# Deadband |Ŝ|<T (60 MW) — FAIL on live replay, history not run

Motivation (live logged v2rb Ŝ vs realised, Mar–Sep 2025, /tmp/sfdiag.py): hourly sign hit 0.60 Apr–Jun → 0.47 Jul, 0.49 Aug; corr 0.25 → ~0.
PnL by |Ŝ| bucket (live, all): 0–5 +10k, 5–10 −74k, 10–20 +156k, 20–40 +455k, 40+ +89k. Wrong-sign days −776k, right-sign +1412k.

Live replay 235 d (sf60_conf live harness, base 2503k), Δ k€ (t), ex-top5, from 07-31:
- db5z  −45 (−0.39), −153, +25
- db5h  −13 (−0.37), −51, +8
- db10z −229 (−1.16), −418, +145
- db10h −13 (−0.37), −51, +8
Helps only in the post-hoc window from 07-31; loses Jan–Jul. Not deployable.
