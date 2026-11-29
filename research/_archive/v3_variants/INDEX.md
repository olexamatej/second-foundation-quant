# v3 Variants Evaluation — Index

Generated: `2026-11-28 20:30 UTC` on `sf-hackathon` (`/srv/hackathon/apps/second-foundation-quant`).
Live: `2025-01-01..2025-02-28` (59d) | Archive: `2023-07-01..2024-12-31` (550d) | Actual live bot: 335,878 EUR.

| variant | live_20MW | live_180MW | arch_20MW | arch_180MW | arch_herd500 | t_vs_v2 (180) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2_current` | 345,810 | 2,230,874 | 2,444,706 | 14,635,436 | -3,854,693 | — |
| `v3_persist` | 376,152 | 2,519,271 | 2,635,047 | 16,367,269 | -1,926,253 | +1.64 |
| `v3_huber` | 393,717 | 2,478,076 | 2,620,930 | 16,406,528 | -1,917,320 | +1.44 |
| `v3_regime` | 331,107 | 2,105,052 | 2,548,927 | 15,692,826 | -2,300,554 | +0.86 |
| `v3_ensemble_2sided` | 377,217 | 2,351,299 | 2,672,067 | 17,004,985 | 1,534,061 | +2.03 |

## Segregated files (load only the file you need)
- `research/v3_variants/methods.md` — definitions of the 4 variants (~1.3 KB)
- `research/v3_variants/live_2025.md` — live 2025 VM replay tables (~2.8 KB)
- `research/v3_variants/archive_2023_2024.md` — archive 20/60/180 MW + 500 MW herd (~4.2 KB)
- `research/v3_variants/metrics.json` — machine-readable summary JSON (~15 KB)
- `research/scripts/eval_v3_variants.py` — runnable evaluator (DO NOT read unless editing; 42 KB)
