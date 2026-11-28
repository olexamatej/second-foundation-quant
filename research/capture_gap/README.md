# Capture gap of live v2rs + two levers (2026-11-28)

**Verdict: HOLD conf10 (no ship), KILL skip<T>, nothing to deploy.** Read-only. No API calls, and nothing in bot/, runs/ or deploy/ changed.

## 1. Decomposition (live v2rs, 44 days 2025-03-29..05-11, 1104 h, 20 MW, 1 order/hour)
Live runs with `max_orders_per_side_per_product = 1`, so on live v2rs = plain v2rb ladder (`n < 2`).
Each hour's gap is split as oracle (20·|s|) − pnl = (i) + (ii) + (iii) + (iv), and the four parts add up exactly
(`decompose.py`).

| | € | % of gap |
|---|---|---|
| oracle / realised PnL | 900k / 300k | capture **33 %** |
| (i) wrong side (20·\|s\|) | 304k | **51 %** |
| (iii) filled on the wrong side (adverse) | 201k | **34 %** |
| (ii) right side, unfilled (limit too tight) | 84k | 14 % |
| (iv) size (< 20 MW) | 11k | 2 % |
| memo: wrong side, *not* filled (loss the limits avoided) | 96k | |
| memo: all-fill counterfactual PnL | 288k | the limits are net **+12k** |

- **Hit rate is 62 %.** Fill rate is 83 % on the right side and 73 % on the wrong side, so the limits select only weakly (1.14×).
  Direction drives 85 % of the gap: (i) plus (iii).
- **By |Ŝ|** (capture %, hit rate, fill fraction): <5: 21 %, 0.54, 0.50 · 5–10: **10 %**, 0.58, 0.66 · 10–20: 22 %, 0.57, 0.88 ·
  20–40: 60 %, 0.74, 0.98 · ≥40: 78 %, 0.74, 1.00. The edge only exists from |Ŝ| ≥ 20. Below 20 the hit rate is a coin flip
  (0.54–0.58), and in those hours the limits act as the filter (the all-fill PnL is lower than the realised PnL in the <20 buckets).
- **By hour block**, the parts are flat: (i) is 47–54 % everywhere, and (ii) is highest at 06–07 (23 %) and 12–13 (18 %).
  Capture is worst at 12–13 (24 %).
- **Window 04-14..05-02 (19 d):** live 53k vs oracle 372k, capture 14 %, average fill ~16 of 20 MW. The brief's 35k/341k came from a
  different cut. All-fill beats realised in 00–05 (+7k) and 12–13 (+6k). It is ≈ equal in 08–10 (14.4k vs 14.5k) and worse in 17–20 (−11k vs +1k).
  The premise "all-fill clearly higher in 8–10" does not hold in this snapshot. It holds for 12–13.

**What the decomposition implies.** Size (iv) is negligible. Unfilled (ii) is small, and more aggression to reclaim it
was already rejected (sf-aggr-limits). The gap is the signal's sign. The only execution handle is *where* to spend
aggression and impact across |Ŝ|. Hence the two levers below.

## 2. Levers (both new vs sf-aggr-limits / sf-lag1-wind)
`levers.py`, 10 orders/side, books otherwise identical to v2rs (`agg20_0.5`), self-impact included.
- **conf<T>**: the +20 aggressive half only when |Ŝ| ≥ T, the plain v2 ladder below T (confidence-conditioned offset).
- **skip<T>**: no trade when |Ŝ| < T, which saves impact on coin-flip hours at 180 MW.
- Controls: inv10 (aggression only when |Ŝ| < 10) and conf999 (= plain v2rb, reference).

**Sizing check (from the brief).** v2rs already sizes q = min(cap, |Ŝ|/(2·0.0195)). The cap binds at |Ŝ| > 2.3 (60 MW) and
|Ŝ| > 7 (180 MW), so allocation by |Ŝ| already exists below those levels. Skipping low |Ŝ| against plain v2rb (thr*_0) had already lost on
550 d (runs/research/sizing/ev_k0.0195.log). Here it is re-tested against v2rs.

**Variants tried: 8** (conf10/15/20, inv10, skip3/5/8, conf999 reference), × 2 sizes.

### History (550 d 2023-07..2024-12, h1_hist engine). Δ vs v2rs, €/day
| variant | MW | Δ/d | t | %+ | hold-out last 30 % (165 d) Δ/d, t | 23Q3 | 23Q4 | 24Q1 | 24Q2 | 24Q3 | 24Q4 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| conf10 | 60 | +212 | 1.62 | 44 | +32, 0.13 | 382 | 707 | 155 | 82 | 197 | −252 |
| **conf10** | **180** | **+770** | **2.42** | 46 | **+104, 0.16** | 1143 | 1605 | 1249 | 519 | 645 | −539 |
| conf15 | 60 | +247 | 1.43 | 45 | −44, −0.12 | 441 | 721 | 169 | 381 | 354 | −584 |
| conf15 | 180 | +1106 | 2.30 | 46 | −109, −0.11 | 1250 | 2267 | 1818 | 1672 | 1168 | −1524 |
| conf20 | 60 | +166 | 0.89 | 44 | −204, −0.53 | | | | | | −751 |
| conf20 | 180 | +875 | 1.59 | 48 | −503, −0.44 | 585 | 1962 | 1984 | 1987 | 604 | −1850 |
| inv10 | 60 / 180 | −159 / −239 | −1.38 / −0.58 | | −456 / −1351 | | | | | | |
| skip3 | 60 / 180 | −298 / −313 | −2.16 / −2.12 | 36 | −550 / −580 (t −2.2) | | | | | | |
| skip5 | 60 / 180 | −453 / −481 | −2.10 / −1.55 | 42 | −974 / −1207 | | | | | | |
| skip8 | 60 / 180 | −897 / −738 | −2.68 / −1.05 | 42–45 | −1276 / −1367 | | | | | | |
| conf999 (= v2rb) | 60 / 180 | +53 / +532 | 0.27 / 0.88 | | −424 / −1246 | | | | | | 24Q4 −946 / −2437 |

Base v2rs: 14.8k €/d at 60 MW and 34.3k €/d at 180 MW. conf999 reproduces sf-aggr-limits' "no offset +292k, t 0.9", which serves as the engine sanity check.

### Live replay (44 v2rs days, D̂ backed out from the live limit, own impact removed, re-filled with KREAL+KDA ≈ 0.028)
| variant | MW | Δ/d | t | %+ | last 30 % (14 d) Δ/d, t |
|---|---|---|---|---|---|
| conf10 | 60 / 180 | +32 / −29 | 0.06 / −0.02 | 39 / 43 | −255 / −91 |
| conf15 | 60 / 180 | +1 / −554 | 0.00 / −0.39 | | −254 / −468 |
| conf20 | 60 / 180 | +98 / +426 | 0.15 / 0.23 | | −307 / +932 |
| skip3/5/8 | 180 | −840 / −1828 / −3368 | −1.0 / −1.5 / −1.8 | | all negative |
| conf999 | 60 / 180 | +52 / +143 | 0.08 / 0.08 | | |

Base v2rs live replay: 18.7k €/d at 60 MW and 42.7k €/d at 180 MW.

## Verdicts
- **conf10: HOLD.** Full-history t 2.42 at 180 MW (5 of 6 quarters positive), but the out-of-sample hold-out is only t 0.16, and
  2024Q4 is negative for every conf variant. Live replay ≈ 0 (−29 €/d). It fails "t ≥ 2 OOS". Most of the in-sample gain
  is 2023Q3–24Q1, the same pattern in which plain v2rb (conf999) beat v2rs historically. conf10 retains about 2/3 of that
  gain with a smaller late-2024 loss (−539 vs −2437 €/d in 24Q4), so it is a strictly better compromise than v2rb, but it is not proven.
- **conf15 / conf20: KILL.** The hold-out is negative.
- **skip<T>: KILL.** Negative at every T on history (hold-out t ≈ −2.2 for skip3) and on live. Low-|Ŝ| hours still pay
  after impact, because the cap already shrinks them below |Ŝ| = 7.
- **inv10: KILL** (control, negative as expected).

If conf10 is revisited, the diff would be default-off and not applied: in `bot/strategy_v2rs.ladder`, add
`CONF_T = float(os.environ.get("SF_V2RS_CONF_T", "0"))` and, when `abs(s_hat) < CONF_T`, return
`_base_ladder(...)`. Ship only after fresh live days give t ≥ 2.

## Reproduce
```
.venv/bin/python research/capture_gap/decompose.py          # decomp.csv, decomp_hours.csv (needs /tmp/sfx/snap)
nice -n 19 .venv/bin/python research/capture_gap/levers.py  # live_daily.csv, hist_daily.csv, summary.csv (~20 s)
```
