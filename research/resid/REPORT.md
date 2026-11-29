# resid: Ŝ + w · průměr denního rezidua za posledních 5 vypořádaných dní — **KILL**

Reprodukce (bez API, data se necommitují):
```
SF_SNAP=<kopie runs/live> SF_V2RB_SHAT=<kopie>/v2rb_shat.jsonl uv run python -I research/sizing/overlay_tilt.py --from 2025-03-01 --to 2025-12-31   # → hours.parquet (VM snap + lokální snap)
uv run python -I research/resid/bt.py archive --out /tmp/resid/arch
uv run python -I research/resid/bt.py live --hours /tmp/resid/ot_vm/hours.parquet /tmp/resid/ot_loc/hours.parquet
uv run python -I research/resid/bt.py --self-check --hours <obě hours.parquet> --daily /tmp/resid/arch/shifts.csv   # → PASS
```
Self-check: look-ahead 0/80 porušení, krátká historie a N=0 dávají 0, clip ±15, vypnutý přepínač je identický s live na 550 dnech,
live replay vs pnl.jsonl má corr 1.000 (3,899 vs 3,908 €/d VM, 8,716 vs 8,710 €/d lokálně).

## Proč čísla z /tmp/sfq/wf.py neplatí jako zlepšení
`runs/live/v2rb_shat.jsonl` loguje **Ŝ_v2r před driftem**. Živý bot (v2rb) už přičítá
`clip(0.5 · EWMA_hl10(denní reziduum s − Ŝ_v2r, dny ≤ D−2), ±15)`. Kandidát je proto skoro totéž co stávající drift,
jen s kratším oknem a k=1. Baseline sign(Ŝ_v2r) ve wf.py drift nemá, takže velkou část zisku tvoří drift, který už běží.
Ve srovnání vs v2r reprodukuji uživatelovo měření (60 MW live replay, A1_L3: +1.6k €/d ≈ +27 €/MW/d, t 1.05).
Proti skutečnému live Ŝ' to ale neplatí.

Rozdíl proti auditu (audit60 bod a): tam šlo o bias **D̂** (cena limitů, DA − D̂ +26). Tady jde o **Ŝ** (strana/velikost).
Bližší precedent je D1 „drift k 1.0“: +891 €/d, t 1.10.

## Varianty
- **B** (stacked): Ŝ_live + clip(w · mean5(s − Ŝ_live)), kde Ŝ_live = Ŝ_v2r + drift.
- **A** (náhrada driftu, = wf.py): Ŝ_v2r + clip(w · mean5(s − Ŝ_v2r)).

Lag L znamená jen dny ≤ D−L. Žebřík v2rs je agg20_0.5, při 20 MW 1 order.

## Archiv, 550 d (2023-07..2024-12), Δ €/d vs live (v2rb drift), engine research/sizing/evaluate.py
| var | 20 MW (t) | 60 MW (t) | 180 MW (t) | drop-top5 60/180 |
|---|---|---|---|---|
| v2r (bez driftu) | −197 (−1.56) | −514 (−1.27) | −601 (−0.59) | |
| B0.5_L3 | +70 (0.42) | +27 (0.05) | −630 (−0.40) | −389 / −1709 |
| B0.5_L4 | +79 (0.46) | +38 (0.07) | −458 (−0.29) | −342 / −1477 |
| B1_L3 | −94 | −666 (−0.83) | −3150 (−1.35) | −1160 / −4612 |
| B1_L4 | −49 | −383 (−0.46) | −2037 (−0.86) | −901 / −3441 |
| A0.5_L3 | +46 (0.33) | +124 (0.27) | −219 (−0.16) | −256 / −1194 |
| A0.5_L4 | −19 | −36 (−0.07) | −196 (−0.14) | −403 / −1126 |
| A1_L3 | −83 | −522 (−0.72) | −2595 (−1.22) | −1007 / −4026 |
| A1_L4 | −82 | −446 (−0.59) | −1728 (−0.80) | −943 / −3079 |

Posledních 90 dní archivu je kladných ve všech variantách (B0.5_L4 +1.5k/+5.3k pro 60/180).
Na celku je ale w=1 záporné všude a w=0.5 ≈ 0 při 20/60 MW a záporné při 180 MW. Bez top 5 dní je záporné všude kromě 20 MW.

## Live replay, 190 d (2025-03-15..2025-12-07), Ŝ inverzí z živých limitů, Δ €/d vs live
| var | 60 MW (t, drop-top5) | 180 MW (t, drop-top5) |
|---|---|---|
| B0.5_L3 | +739 (0.76, −494) | +2051 (0.76, −1517) |
| B0.5_L4 | −461 (−0.48, −1372) | −2030 (−0.73, −4845) |
| B1_L3 | +718 (0.52, −1059) | +2132 (0.54, −2945) |
| B1_L4 | −676 (−0.49) | −2598 (−0.65) |
| A0.5_L3 | +1179 (1.30, −88) | +3193 (1.25, −308) |
| A0.5_L4 | −305 (−0.33) | −899 (−0.35) |
| A1_L3 | +833 (0.65) | +3336 (0.91) |
| A1_L4 | −715 (−0.55) | −2130 (−0.56) |

Znaménko se otočí mezi lagem 3 a 4. Konzervativní lag 4 vychází v živých datech záporně a archiv dává ≈ 0 nebo méně.
Podmínka „archiv ≥ 0 a live > 0“ tak není splněna. Bez top 5 dní je záporné i při lagu 3.

## Verdikt
**KILL.** Do bot/ nic nepřidáno, nasazení nedoporučuji. Pokud by se měl drift měnit, pak jen přes stávající `SF_V2RB_K`.
Ani to ale nemá gate: D1 drift k 1.0 dal +891 €/d, t 1.1, a archivní w=1 je tady záporné.
