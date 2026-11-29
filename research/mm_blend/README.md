# Book + R_hat MM blend (BL_c120_mJ60): curve re-clear

Variant, fixed before the out-of-sample checks:
- 0.5 × book (jump 120/60);
- plus 0.5 × the R_hat convex MM (all 24 h, centre R_hat + 60 €·z·w(h)).

Both legs are netted into one non-crossing ladder. The code is in `bot/strategy.py`; it is off until the user OKs it
(`RHAT_BLEND`).

Method:
- Released DA curves, own live book stripped, candidate re-added, all 24 h.
- Δ is against the 8f4436b book (jump 80/40), at k 0.02.
- Sanity check: the OWN re-clear reproduces live fills and the DA price exactly (corr 1.000, mean |Δ| 0.0).

| window | BL_c120_mJ60 Δ/day | unified 0.55 (live 1dc4ceb) Δ/day |
|---|---|---|
| 180 MW 11-23..02-14 (grid window, 84 d) | +7.0k (t 2.44) | +6.0k (t 1.28) |
| 180 MW 02-15..03-31 (45 d) | +8.1k (t 2.01) | +5.9k (t 0.98) |
| **180 MW 04-05..07-03, fresh (90 d)** | **+4.5k (t 2.33)**, ex5 +2.2k; k 0.0087/0.028: t 2.56/2.16 | +1.1k (t 0.25), ex5 −4.8k |
| 60 MW 2026 (310 d) | −0.35k (t −0.95) | −3.5k (t −2.33) |
| 60 MW 2025 (53 d) | +0.57k (t 0.90) | −1.4k (t −0.53) |

- `h2h3.py`: curves to 03-31.
- `h2h4.py`: fresh curves 04-05..07-03 (`research/fresh_data/fetch_curves.py`), Q from `/tmp/sf_r3x/fresh/h/base.parquet`,
  own book from VM `pnl.jsonl`.
- `contract.py`: decide() on a live brief. 0.07 s, 0 crossings, ≤ 10 orders per side, ≤ 180 MW, 0 clip loss.

Caveat: the book leg is modelled as market orders at the composed q. The live book uses limit tranches near DA.
