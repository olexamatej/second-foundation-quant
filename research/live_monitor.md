# Live monitor: kdy vrátit v2 → v0 (kill switch)

Read-only. Skript: `research/scripts/live_monitor/check.py` (verdikt OK / WATCH / ROLLBACK), reference:
`research/scripts/live_monitor/ref.json` z `build_ref.py` nad denními CSV z `bot/_v2_backtest.py`
(walk-forward 2023-07-01..2024-12-31, 550 dní). **Od 21:08 CET ref = konfigurace live:** v2 s feeds, 1 order/stranu
@20 MW a 10 orderů @60/180 MW (CSV reviewera 40ee06ed, /tmp/review/bt/v2_{20_1,60_10,180_10}.csv, skript
/tmp/review/gate.py), v0 @1 order. Předchozí ref bez feeds a s 1 orderem je v `ref_nofeeds.json`. Monitor nikdy
neposílá ordery, nevolá API ani nesahá na bota; rollback dělá c90498d0 (`cp bot/strategy_v0.py bot/strategy.py`).

```
uv run python bot/_v2_backtest.py --strategy bot.strategy_v2:decide bot.strategy_v0:decide \
    --limit-mw 60 --max-orders 10 --csv-dir /tmp/sfbt        # 20 MW s --max-orders 1, 180 MW s 10
# build_ref čte bot.strategy_v{2,0}_decide_{L}_1.csv: ladder CSV přejmenovat (viz /tmp/sfbt_live)
uv run python research/scripts/live_monitor/build_ref.py --csv-dir /tmp/sfbt_live
uv run python research/scripts/live_monitor/check.py [--json]
```

## Statistika

Jedno kolo = jeden simulovaný den. Pro kolo i s limitem L_i (podle času odeslání: do 00:00 CET 20 MW, od 00:00
60 MW, od 04:00 180 MW) bere backtest v2 @L_i: střední denní PnL μ_L a sd σ_L. Okno = posledních min(n, 20) v2 kol:

  z = Σ (PnL_i − μ_{L_i}) / sqrt(Σ σ_{L_i}²)

## Pravidlo

**ROLLBACK** (stačí jedno):
1. **Výkon:** v okně ≥ 10 v2 kol a z < z_crit(L) **a** průměrné PnL okna < očekávaný den v0 (μ_v0,L). Druhá podmínka
   zaručuje, že rollback dává smysl: v2 v okně vydělalo méně, než by čekaně vydělalo v0.
2. **Provoz:** ≥ 3 z posledních 5 odeslání po swapu mají neprázdný `error` nebo prázdnou knihu (`n_orders == 0`).
   v2 při chybě padá do v1 → v0; prázdná kniha znamená, že nejede ani to.

**WATCH** (jen hlásí): z < watch_z(L); 1–2 chyby / prázdné knihy v posledních 5; v2 kniha < 6 orderů (vypadá jako
fallback v0, které obchoduje 2–3 hodiny); poslední kolo pod p01 denního PnL backtestu; fill < 0.5 v okně;
> 180 s bez odeslání (stall bota, to je provozní problém, rollback strategie ho neřeší).

Hit rate (podíl obchodovaných hodin se ziskem) a podíl ziskových kol jen vypisuje: v backtestu 67 % ziskových dní,
je to příliš hlučné na samostatný práh (σ podílu z 20 kol ≈ 0.1).

## Prahy a falešné poplachy

Kalibrace: kruhový block bootstrap backtestových dní (bloky po 10 dnech drží pohromadě série špatných dní,
např. prosinec 2024), 2000 cest o délce režimu (20 MW: 210 kol 20:33–00:00 po 60 s; 60 MW: 480 kol po 30 s;
180 MW: 720 kol po 20 s za 4 h). z_crit = nejmírnější práh, při kterém pravidlo 1 na cestě daného režimu vystřelí
nejvýš v 5 % cest, i když v2 jede přesně jako v backtestu. watch_z stejně pro 25 %.

| limit | kol v režimu | μ v2 / den | σ v2 | μ v0 / den | p01 dne v2 | z_crit | FA režim | FA hist 150 | detekce edge→v0 40 | detekce obráceně 40 | watch_z (FA) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 MW (n=1) | 210 | 4 723 | 10 687 | 466 | -18 566 | **-3.35** | 4.5% | 0.0% | 34% | 97% | -2.75 (24%) |
| 60 MW (n=10) | 480 | 12 919 | 31 416 | 1 269 | -55 908 | **-3.60** | 5.0% | 0.0% | 20% | 93% | -3.1 (23%) |
| 180 MW (n=10) | 720 | 29 040 | 87 760 | 2 674 | -166 983 | **-3.85** | 4.8% | 0.0% | 7% | 63% | -3.3 (23%) |

Backtest v2 s feeds 30 d / 90 d / celkem: 20 MW 54.0k / 559k / 2.60M (Sharpe d 8.44); 60 MW n=10 139k / 1.59M /
7.11M (7.86); 180 MW n=10 226k / 3.95M / 15.97M (6.32, maxDD −633k). v0 @1 order: 21.9k / 113k / 257k (20 MW),
57.8k / 315k / 698k (60), 106.6k / 741k / 1.47M (180). Původní ref bez feeds a s 1 orderem (`ref_nofeeds.json`) měla
z_crit −3.45 / −3.65 / −3.85 a @180 MW v2 30 d −26.6k pod v0; s feeds a žebříčkem je v2 @180 MW +226k.

Čtení: `FA režim` = pravděpodobnost falešného ROLLBACK za celý režim, když v2 funguje jako v backtestu.
`FA hist 150` = totéž na skutečných souvislých 150denních úsecích backtestu (bez bootstrapu). `detekce` = podíl
cest, kde pravidlo vystřelí do 20 / 40 kol, když (a) edge v2 zmizí na úroveň v0 (stejný šum), (b) v2 obchoduje
obráceně (střed −μ).

V EUR (plné okno 20 kol): ROLLBACK, když součet posledních 20 v2 kol < **−66k @20 MW**, **−247k @60 MW**,
**−930k @180 MW** (= 20·μ + z_crit·σ·√20). Průměr okna pod v0 je pak splněn vždy.

Důsledek: denní šum v2 (σ ≈ 3–4 × μ) neumožňuje rychle poznat, že edge jen *zeslábl* na úroveň v0 (detekce do 40 kol
7–34 %). Pravidlo spolehlivě chytí jen hrubé selhání (obrácené znaménko, bug, výpadek vstupů). To je záměr: v2 má
v backtestu ~8× vyšší střední den než v0, takže zbytečný rollback stojí víc než pozdní.

## Od 21:47 CET: ref = v2rd

Live strategie se měnila bez změny značky v `pnl.jsonl` (pořád `v2`): v2 s feeds do 21:31 CET, v2rd (d37d184)
od 21:31, v2rb (7e06166, v2rd + drift posun Ŝ) od ~21:36 (`strategy` v bot.jsonl). Pro v2rb backtest CSV není, takže
aktivní `ref.json` = v2rd z gate reviewera s `da` (/tmp/review/bt/v2rdDA_{20_1,60_10,180_10}.csv, přes symlinky
v /tmp/sfbt_v2rd), ref v2 je v `ref_v2.json`.

| limit | μ v2rd / den | σ | z_crit | součet 20 kol | watch_z | FA hist 150 | detekce edge→v0 40 | obráceně 40 |
|---|---|---|---|---|---|---|---|---|
| 20 MW (n=1) | 5 154 | 10 617 | **-3.25** | < −51k | -2.7 | 0% | 49% | 99% |
| 60 MW (n=10) | 14 226 | 31 324 | **-3.55** | < −213k | -3.05 | 0% | 29% | 97% |
| 180 MW (n=10) | 33 810 | 88 236 | **-3.80** | < −823k | -3.25 | 0% | 12% | 84% |

## Pozor

- Live dny jsou leden 2025, mimo historii. μ z celé walk-forward je konzervativní (posledních 90 d bylo výš).
- Kola 20 MW před 20:47 CET jela v2 bez feeds (nižší μ), v okně 20 kol už nejsou.
- Pokud se změní konfigurace live (v3, jiný počet orderů, β, K), přepočítat ref pro tu konfiguraci.
- Strategie kola je z `pnl.jsonl` (`strategy`, podle SWAP_UTC v bot/pnl_watch.py). Po rollbacku přibudou kola `v0`,
  okno v2 se pak už nemění.
