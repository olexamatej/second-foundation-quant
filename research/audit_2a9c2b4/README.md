# Audit 2a9c2b4 (`ew5-nel-8-44`, alpha 0.60): skutečný alpha, nebo páka?

Read-only audit stejnou metodou jako `research/audit_rhatu055/`. Do `bot/` ani live jsem nesahal. Data:
- Refresh 2026-11-29 04:39.
- Křivky `data/orders_decode/curves ∪ data/sf_shadow/curves` do **2027-09-01**.
- Live PnL log do 2027-09-21.
- Baseline:
  - **U55** = 1dc4ceb (live 07-01..09-10)
  - **CUR** = 8f4436b book (alpha 0.0)
  - **NEW** = 2a9c2b4

PnL je `q·(rt − k·(q − q_own) − cp)` s k 0.02, vlastní objednávky jsou z křivek stripnuté.

## TL;DR

- **Reprodukce sedí.** Jeho metodikou (pre-R3 dny s capem 180) vychází NEW − U55 takto:

  | okno | n | moje Δ (t) | Matyáš |
  |---|---:|---:|---:|
  | R2a | 238 | +5.4k (2.46) | +3.7k |
  | R2b | 232 | +6.4k (2.73) | +7.0k |
  | R3 do 08-07 | 258 | +7.4k (2.84) | +7.1k (t 2.63) |
  | vše | 728 | +6.4k (4.64) | +5.9k (t 4.14) |

  Bug ani look-ahead jsem nenašel.
- **Cap 180 na R2: ano, znovu.** Tentokrát to ale znaménko **nemění**. Při skutečném capu 60 vychází R2a +3.2k (t 3.84) a R2b +3.7k (t 4.27), za všech 753 d +4.7k (t 4.75).
- **Overfit je reálný.** Na stejných dnech ladil zhruba 11 parametrů a přínos v čase klesá:
  - R3 H1 +10.1k (t 2.54)
  - H2 +4.6k (t 1.39, ex5 +0.6k)
  - **čisté OOS 08-08..09-01 (25 d): +1.2k, t 0.18, ex5 −12.9k**
- **Riziko: zisk odpovídá páce.** Průměrné |q| je 87 MW proti 50 MW u U55. Sharpe je stejný, ale max DD a nejhorší den jsou o 35–55 % horší.
- **Verdikt** (rozhoduje uživatel):
  - ROLLBACK na 1dc4ceb **ne**.
  - KEEP formálně prochází Tier A, ale znamená vědomé zvýšení rizika, ne prokázaný edge.
  - Kdo nechce vyšší drawdown, má volit ROLLBACK na 0.0, ne na 1dc4ceb.

## 1. Validace

| kontrola | výsledek |
|---|---|
| re-clear vlastních objednávek vs reálné PnL, 753 d | corr **1.0000**, +2,513 vs +2,512 |
| simulovaný NEW ladder vs skutečný live book 2a9c2b4 (09-11..09-14, bez křivek) | buy MW corr **1.0000**, nejlepší buy/sell cena corr 0.998, průměrný posun +2.2 € (bias cache) |
| `wind_jump_z` v live vs `base.jz` | stejná definice (průměr 4 forecasterů D 00 − D−1 23, (x+300)/2300) |
| load jump | `jlz = clip((load_forecaster_2(D,00) − load_forecaster_2(D−1,23))/1200, ±4)`, váha 1.0 h<12, 0.5 jinak, přesně dle commitu |

## 2. Reprodukce a cap (Δ/den NEW − U55, k 0.02)

| okno | n | cap 180 na R2 (Matyáš) | skutečné capy | Matyáš uvádí |
|---|---:|---:|---:|---:|
| R2a | 238 | +5.4k t 2.46 | **+3.2k t 3.84** | +3.7k |
| R2b | 232 | +6.4k t 2.73 | **+3.7k t 4.27** | +7.0k |
| R3 do 08-07 (jeho 258 d) | 258 | +7.4k t 2.84, ex5 +4.9k | stejné | +7.1k t 2.63 |
| vše do 08-07 | 728 | +6.4k t 4.64 | +4.8k t 4.84 | +5.9k t 4.14 |
| vše | 753 | +6.3k t 4.61 | **+4.7k t 4.75**, ex5 +3.9k | — |

- Rozdíl v R2a (+5.4k vs jeho +3.7k) nejspíš vychází z R̂ cache a z rozdílu v počtu dní (238 vs 241). Znaménko i řád sedí.
- Na rozdíl od 1dc4ceb vychází NEW lépe i při capu 60. Větší rozdíl na R2 při capu 180 ale znovu ukazuje, že část čísla je kontrafaktuál „180 MW book na 60 MW křivkách“.
- NEW − CUR (0.0) při skutečných capech: R2a +0.4k, R2b +0.9k, R3 do 08-07 +10.8k (t 2.80), vše +4.5k (t 3.06).
- Citlivost na k (R3 / OOS): 0.0087 +9.0k / +2.3k; 0.02 +7.4k / +1.2k; 0.028 +6.2k / +0.4k. Přínos s rostoucím dopadem klesá, což sedí na efekt velikosti.

## 3. Overfit

**Laděné volby na stejných 710 dnech** (`exp_beat_els.py` nebyl commitnutý, výčet je z diffu):
- alpha
- EWMA half-life, okno a prior
- noční EUR a večerní EUR
- load EUR a load SD
- volba `load_forecaster_2` a hodinové váhy
- M_START a M_END

Celkem zhruba 11 parametrů a voleb, bez holdoutu.

| test | NEW − U55 |
|---|---|
| R3 H1 (11-23..03-31) | +10.1k t 2.54, ex5 +5.2k |
| R3 H2 (04-01..08-07) | +4.6k t 1.39, ex5 +0.6k |
| **OOS 08-08..09-01 (25 d, po jeho okně)** | **+1.2k t 0.18, ex5 −12.9k** |
| měsíčně R3 | XI +6.9k, XII −1.8k, I +9.7k, II +12.3k, III +21.2k, IV +1.0k, V +12.9k, VI +8.0k, VII +1.3k, VIII −2.0k |

Leave-one-feature-out, příspěvek = NEW − (NEW bez prvku):

| prvek | R3 do 08-07 | H1 | H2 | OOS | R2 @60 |
|---|---:|---:|---:|---:|---:|
| EWMA bias (21 d, hl 5, prior 2) | +0.3k t 0.30 | +1.0k | −0.4k | +0.9k | +0.2k t 0.72 |
| noční/večerní jump +25/+12 | **+2.7k t 2.18** | +3.5k | +1.9k | +2.9k t 0.80 | +1.3k t 4.58 |
| load jump −6 | +1.1k t 1.58 | +1.1k | +1.0k | +1.1k t 0.78 | +0.4k t 2.43 |
| ladder 8/44 (vs 12/62) | **+3.2k t 2.17** | +4.4k | +2.1k | **−2.1k t −0.56** | +1.8k t 4.86 |
| alpha 0.60 (vs 0.55) | +0.6k t 1.96 | +0.5k | +0.6k | −1.0k t −1.19 | +0.2k t 3.32 |

- Noční a večerní jump a load jump drží znaménko ve všech oknech včetně OOS. Ty dva prvky vypadají jako skutečný signál.
- EWMA bias nepřidává nic.
- Ladder 8/44 je největší položka a v OOS se otáčí. Jde zároveň o prvek, který nejvíc zvyšuje objem.

## 4. Riziko (R3, skutečné capy)

| | okno | průměr/den | sd | Sharpe (den) | max DD | nejhorší den | q05 | průměr \|q\| |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| CUR (0.0) | R3 do 08-07 | +11.8k | 46.6k | 0.253 | −240k | −135k | −44k | 41 MW |
| U55 (1dc4ceb) | R3 do 08-07 | +15.2k | 62.8k | 0.242 | −300k | −230k | −58k | 50 MW |
| **NEW** | R3 do 08-07 | **+22.6k** | **93.0k** | **0.243** | **−411k** | **−269k** | −106k | **87 MW** |
| CUR | OOS 08-08.. | −3.3k | 38.1k | — | −173k | −91k | | 41 MW |
| U55 | OOS 08-08.. | +7.0k | 50.3k | 0.140 | −162k | −100k | | 46 MW |
| NEW | OOS 08-08.. | +8.2k | 70.7k | 0.117 | −191k | −108k | | 77 MW |
| CUR / U55 / NEW | 07-01..09-01 | +1.5k / +7.8k / +7.2k | | | −239k / −214k / **−346k** | −135k / −145k / −201k | | 39 / 44 / 79 MW |

- **NEW ≈ U55 × 1.48.** Poměr průměrů na R3 je 22.6/15.2 = 1.48 a poměr sd je také 1.48, takže Sharpe zůstává stejný.
- Korelace denního rozdílu ve velikosti s denním Δ je jen 0.13, takže páka nevysvětluje každý den. V součtu je ale profil zisku i rizika stejný jako u U55 zvětšeného o polovinu.
- Live fills: 8f4436b 690 MW/den, 0.55 1142 MW/den, 2a9c2b4 **2014 MW/den**.
- Commit tedy dělá přesně to, co jeho popis tvrdí („close gap vs top 2“): zvětšuje pozice.

**Live drawdown 0.55 (−629k mezi 07-01 a 09-10):**
- Vznikl hlavně ve dnech 08-31..09-07 (−98k, −61k, −36k, −19k, −134k, +1k, −127k, −154k).
- Do 09-01 (poslední den s křivkami) měla simulace U55 DD −214k, re-clear našeho skutečného booku −223k a CUR −239k. Do té doby tedy 0.55 neztrácel víc než 0.0.
- Úsek 09-02..09-10 zatím nejde rozložit (chybí křivky). Je to první věc, kterou je potřeba přepočítat, až monitor stáhne křivky po 09-01.
- Protože NEW má zhruba 1.5× sd, dá se na takovém úseku čekat zhruba 1.5× ztráta. Tohle je **odhad, ne měření**.

**Live 2a9c2b4 (09-11..09-21, 11 d):** +32.4k/den, sd 82k, max DD −89k, nejhorší den −89k. Je to jen úroveň, ne párové srovnání. Kontrafaktuál bude možný až s křivkami.

## 5. Verdikt

**Tier A** (změna velikosti a modelu, takže Tier A, ne B). Kritéria: 550+ d paired t ≥ 2, live ne horší, ex5 > 0.
- NEW vs U55: historie 753 d t 4.75 při skutečných capech, ex5 +3.9k. OOS +1.2k (t 0.18) není horší. **Formálně PASS.**
  - Historie je ale celá in-sample pro zhruba 11 laděných parametrů.
  - Jediné čisté OOS má ex5 −12.9k.
- NEW vs CUR (0.0): historie t 3.06, ex5 +3.0k, OOS +11.6k t 1.09 (ex5 −7.8k). Formálně PASS se stejnou výhradou.

**Doporučení** (rozhoduje uživatel):
1. **ROLLBACK na 1dc4ceb ne.** NEW je ve všech in-sample oknech lepší nebo stejný při obou capech, OOS je ±0. 1dc4ceb navíc sám v auditu 1 Tier A/B neprošel. Rollback na něj by snížil riziko jen napůl a žádný edge by nepřinesl.
2. **KEEP je obhajitelný jako vědomé rozhodnutí o velikosti.** Očekávaný zisk roste zhruba úměrně riziku a max DD je zhruba 1.4× vyšší než u 0.55 a 1.7× vyšší než u 0.0. Nový alpha prokázaný není, OOS je zatím jen 25 dní a ex5 je v něm záporné.
3. **ROLLBACK na 0.0** volit, pokud vadí drawdown kolem −400k na R3 nebo opakování úseku 08-31..09-07 ve větší velikosti. Je to stejné doporučení podle rizika jako v auditu 1.
4. Než se otočí další knob, je potřeba:
   - stáhnout křivky 09-02..09-21 a přepočítat tamní OOS i live úsek (NEW, U55 a CUR párově);
   - zvážit, zda neponechat jen prvky stabilní v OOS (noční/večerní jump a load jump) s ladderem 12/62. To je ale **netestovaná** kombinace a nová volba na stejných datech, proto ji nenasazovat bez čistého OOS.

## Soubory

- `h2h.py`: re-clear 753 dní (2025-07-31..2027-09-01). Obsahuje varianty CUR/U55/NEW, leave-one-out (NEW-ew/-ne/-load/-lad/-a55) a OWN, každou při skutečném capu i při capu 180 na pre-R3 dnech. Přidává i ladder kontrolu proti live booku 09-11+. Výstupy jsou v `/tmp/audit2a9/`.
- `analyze.py` → `results.txt`; `live.py` → `results_live.txt` (live PnL podle strategie, DD a fills).
- Own books se berou z lokálního `runs/live/pnl.jsonl` sloučeného s VM logem (VM log nemá 2025-11..2027-03, viz audit 1).
