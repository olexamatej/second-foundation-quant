# SF hackathon: co víme (rozcestník)

Stav k 28. 11. 2026, 20:45 CET. Data: zero-team historie `data/history/bf318d54…/`, 2023-01-01 až 2024-12-31 UTC (731 dní).
Podrobnosti: [discovery.md](discovery.md) (jak trh funguje, signály), [impact.md](impact.md) (náš vliv na cenu, sizing),
[pitfalls.md](pitfalls.md) (pasti v provozu a v číslech). Rozhodnutí o strategiích: [../FINDINGS.md](../FINDINGS.md).

Inventúra archívu, najnovšieho exportu z VM a použiteľných live features je v
[dataset analysis](dataset_analysis.md).

Úrovně jistoty: **jisté** = reprodukováno přesně (R² ≈ 1 nebo 100 % shoda); **odhad** = walk-forward s t-statistikou;
**hypotéza** = odvozené, z historie neověřitelné.

## 1. Jisté: jak vznikají ceny

| Zjištění | Číslo | Zdroj |
|---|---|---|
| DA = clearing aukce; pravidlo schodu kupujících reprodukuje cenu i objem | 100 % z 17 544 h | impact.md §1, `bot/impact.py:clear` |
| OZE a load v DA = pevný vážený blend providerů | solar 0,366/0,069/0,377/0,188, wind **0,664**/0,212/0,054/0,070, load ¼ každý; R² 1,0000 | discovery.md §3, `bot/features.py` `DA_WEIGHTS` |
| Termika v DA = `thermal_announced_mw` = 33 925 − výpadky ohlášené k gate | reziduum medián 0 | discovery.md §4 |
| Realised = DA + lineární cena nerovnováhy (skutečnost − DA pohled) | −0,0195 €/MWh na MW OZE, +0,0211 load, −0,0100 termika; R² 0,909 (15 min), 0,930 (h) | discovery.md §2, impact.md §3c |
| Realised **není** merit-order re-clearing; komodity spread nevysvětlují | rmse 30 vs 13; R² 0,004 | discovery.md §2 |
| Koeficient nerovnováhy je stabilní po hodinách, letech i znaménku | −0,0191 až −0,0200 | impact.md §3c |

Důsledek: **spread ≈ 0,02 × chyba DA pohledu v MW.** Edge = předpovědět chybu DA pohledu k gate (12:00 UTC D−1).

## 2. Odhad: kde je edge (walk-forward 2023-04 až 2024-12, 641 dní, 180 MW)

| Signál | EUR/den bez nákladů | t | Po nákladech (prop. sizing) |
|---|---|---|---|
| **struct_all** (všechny složky níže) | **35 354** | 8,6 | **19 403** (t 5,3) |
| ↳ wind: DA převažuje F1, který podstřeluje o 672 MW (blend +549 MW) + revize běhů | marginálně +21,6k | | |
| ↳ termika: skutečnost o 727 MW pod ohlášenou, `returning_outage_mw` | marginálně +10,7k | | |
| ↳ load: hodinový tvar F4 (±1 GW) + revize | marginálně +4,1k | | |
| ↳ solar: revize běhů −9 h → −1 h | marginálně +3,4k | | |
| hour_mean (≈ strategie v0) | 8 778 | 2,9 | ~0 |

- 20 z 21 měsíců v plusu, jediný záporný 2024-12 (−192k), hned před začátkem live dat.
- Chyba předpovědí sama je ex ante skoro nepředvídatelná (OOS R² 0,00–0,04); edge je v **systematických biasech a momentu revizí**,
  ne ve „výběru nejlepšího providera“ (chyby providerů korelují 0,68–0,84).
- Strategie v0 na 20 MW: +412 EUR/den (`bot/backtest.py`), resp. +364 (backtest harness forku). Řádový odhad, in-sample ve volbě pravidla.

## 3. Náklady a sizing

| Položka | Číslo | Jistota |
|---|---|---|
| DA impact našeho objemu | 0,0087 €/MWh na MW (180 MW → 1,56 €/MWh průměr, medián 0,58, p99 19) | jisté (z křivek, zero-team) |
| Realised impact našeho nedodaného objemu | 0,0195 €/MWh na MW | **hypotéza** (koeficient jistý, zda se naše pozice počítá jako nerovnováha, neověřeno) |
| Celkem | k ≈ 0,028 → optimum v\* = \|ŝ\| / (2k) ≈ 17,6·\|ŝ\| MW; plných 180 MW až od \|ŝ\| ≥ 10 | odhad |
| Herding (ostatní týmy 1 000 MW na stejné straně, 2 roky, 180 MW) | taker (cap/floor) −13,7M vs limit `DA0 + 0,25·ŝ` +1,0M | odhad (DA0 idealizovaný) |
| Limit místo cap/floor i bez ostatních týmů | +21 % | odhad |

Funkce: `bot/impact.py` → `optimal_volume`, `limit_price`, `impact_mw`.

## 4. Strategie a stav nasazení

Podrobně (gate tabulka, live PnL po dnech): [strategies.md](strategies.md).

| Verze | Co dělá | Ověřeno na | Stav |
|---|---|---|---|
| v0 (`bot/strategy_v0.py`) | znaménko 60denního hodinového průměru spreadu, \|t\| ≥ 3, plný limit, cap/floor ceny | gate @20 MW: 30 d 21,9k, Sharpe 3,6 | live 20:19–20:33 CET, +1 848 za 4 sim. dny; záloha pro rollback |
| v1 (`bot/strategy_v1.py`, `_v1_*`) | forecast spreadu z feedů | gate: Sharpe 6,1, ale 30 d jen 8,9k | nenasazeno |
| **v2** (`bot/strategy_v2.py`, `_v2_*`) | v1 + strukturální model + sizing \|Ŝ\|/(2k) + limitní ceny | gate @20 MW prošlo: bez feeds Sharpe 6,7, s feeds 8,4 | **live od 20:33 CET bez feeds**, +95,6k za 9 sim. dní, rank 2/21 |
| v3 (`bot/strategy_v3.py`, `_v3_core.py`) | v2 + víkend×hodina a den v týdnu | gate 60/180 MW běží | necommitnuto |
| Hetzner `spread_blend` | obchoduje skoro každou hodinu | nic, kód není v repu | nepoužívat |

Harmonogram limitů: do 00:00 CET 60s kola / 20 MW, 00:00 30s / 60 MW, 04:00 20s / 180 MW. Live DA impact je 0,0041 €/MWh na MW
(diag C), tedy polovina historických 0,0087. Ostatní týmy posílají hrubé knihy a na našich hodinách se neherduje.

## 5. Otevřené otázky pro live data

1. Počítá simulátor naši pozici jako nerovnováhu? Test: reziduum (realised − model z fundamentů) regresovat na čistý tok týmů
   z živých `day-ahead-curves`; sklon ≈ −0,02 = ano.
2. Kolik objemu a kterým směrem posílají ostatní týmy (živé křivky) → `others_mw` v `optimal_volume`.
3. Platí `DA_WEIGHTS` a `SPREAD_PER_MW` i v live (jsou fitované na celé historii)?
4. Jak dobře odhadneme DA0 pro limitní cenu (netestováno).

## Skripty

`scripts/discovery/`, `scripts/impact/` a `scripts/diag/` (diagnostika živého úvodního kola a impactu, původně `/tmp/diag_*`) jsou archivované analytické skripty, původně v `/tmp/sfd` a `/tmp/impact`.
Čtou a zapisují mezivýsledky (`*.parquet`) v `/tmp/...`, které v repu nejsou; pro reprodukci nejdřív spusť `discovery/build.py`
a upravte cesty. Znovupoužitelná logika je v `bot/features.py`, `bot/impact.py` a `bot/backtest.py`.
