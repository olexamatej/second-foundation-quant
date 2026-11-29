# Crowd mechanika: nezávislé adversariální ověření (v1, 23:45 CET, 185 živých dní @20 MW)

Skripty: `fetch.sh` (jen GET na dashboard, bez klíče), `analyze.py`, `adversarial.py`. Data jsou v `data/` (gitignore), výstup v `out_v1.txt`.
Na hru se nic neposílalo, VM logy jsou jen čtené (`ssh cat`).

## 1. Pravidla: společná křivka, sdílená DA cena a realised závislé na pozicích (potvrzeno z kitu)
- **Jedna společná křivka a jedna cena:** „Consumers, producers and players submit bids and asks. The clearing price is where the supply and demand curves meet, and every cleared participant receives it. Your orders are part of the curves, so large ones can shift the price.“ (`kit/02_game-description.md:29-31`). Orders týmů soutěží s nabídkami trhu (`kit/02_game-description.md:13-14`).
- **Živé křivky obsahují ordery týmů:** `GET /api/game/day-ahead-curves` „includes team orders“ (`kit/05_data-reference.md:102`). Historie je zero-team a živé výsledky obsahují impact od orderů týmů (`kit/05_data-reference.md:64-65`).
- **Realised/settlement:** „Energy must be physically delivered, and keeping the grid balanced has a cost. Your orders are not physically delivered, so they can affect it. The exact rules are not disclosed“ (`kit/02_game-description.md:37-39`). Živé realizované fundamenty se mohou od zero-team lišit (`kit/05_data-reference.md:83-84`). Kit tedy připouští závislost settlementu na pozicích, ale neuvádí vzorec. Ten je potřeba změřit, viz oddíl 2.
- Rekonstrukce clearingu je 100 % (`research/impact.md:8-16`). Mechanický posun DA na živých křivkách je 0,0068–0,0076 EUR/MWh/MW (`research/crowd180/REPORT.md:22`).

## 2. Měření na živých datech
**Identifikace:** model spreadu je fitovaný na zero-team archivu 2023–24. Vstupy jsou chyby realizovaných fundamentů proti forecast blendu (wind, solar, load, termika), interakce s napjatostí a hodina. Výsledek: R² 0,933, OOS 2024 0,935, sd denního průměru rezidua 5,75. Na živých dnech reziduum rS = spread − model obsahuje vše, co přidávají týmy. Tok shluku: Fc = (n_plný_nákup − n_plný_prodej)·cap. Týmy se počítají podle `matches_benchmark` z `/api/teams/day`, bez nás. Fyzika: sklon rS na Fc je −k_DA − k_real, tedy −0,0075 jen DA, nebo −0,027 při realised 0,0195.

| specifikace (denní, NW SE) | sklon rS ~ Fc [EUR/MWh na MW] |
|---|---:|
| holý | −0,0455 ± 0,0054 |
| + lag-1 znaménko + rS(D−1) | −0,0383 ± 0,0055 |
| + úroveň spreadu D−1, D−2 | −0,0349 ± 0,0058 |
| + měsíční FE | −0,0348 ± 0,0064 |
| + predikce modelu (mis-scaling v live) | −0,0366 ± 0,0052 |
| jen dny s lag-1 < 0 / > 0 (režim fixní) | −0,0375 ± 0,0064 / −0,0444 ± 0,0158 |
| podobdobí led–úno / bře–½dub / ½dub–čvn | −0,036 / −0,026 / −0,039 |
| blokový bootstrap (10 dní), 90% CI | [−0,048; −0,031] |
| tok všech týmů (Σ implied_avg_mw + my), n=74 | −0,0311 ± 0,0041 |
| **placebo: archiv bez týmů, simulovaný lag-1 shluk** | **+0,0044 ± 0,0021** (confound má opačné znaménko) |

- **Dávka a odezva:** Fc ≤ −150 → rS +10,4; −150..−90 → +7,0; −90..−30 → +4,2; ±30 → +1,7; > +30 → −1,6 EUR/MWh.
- **Na tým:** každý tým v plném prodeji při 20 MW zvedne spread o **+0,62 ± 0,15 EUR/MWh**. Fyzika DA + realised dává 20 × 0,027 = 0,54.
- **Hladina:** průměrný tok všech týmů je −99,5 MW/h, krát 0,031 dává +3,1. Průměrné živé rS je +3,28 ± 0,50.
- **Naše vlastní pozice, uvnitř dne s day FE:** −0,036 ± 0,025 na MW našeho fillu. Náš fill se tedy pravděpodobně také počítá jako nerovnováha. Je to slabé (t 1,5), ale konzistentní.
- **Rozdělení na DA a realised:** rD = DA − náš D̂ je příliš zašuměné, sklon −0,012 ± 0,018, nerozhodne. Používám mechanické k_DA z křivek a realised dopočítávám jako zbytek.

## 3. Verdikt v1 (před 60MW daty)
**Efekt reálně existuje a je velký.** Tok týmů posouvá spread s t ≈ 6–8. Efekt drží při fixním režimu, napříč obdobími a confound z lag-1 má opačné znaménko. Velikost odpovídá tomu, že **pozice týmů vstupují do nerovnováhy a realised cena se pohne**, ne jen DA.

| odhad pro 180 MW (lineární extrapolace) | bodově | 90% CI |
|---|---:|---:|
| kk_DA (mechanika, živé křivky) | 0,0075 | 0,0068–0,0086 |
| kk_realised (na MW Fc, zbytek po DA) | 0,028 | 0,023–0,040 |
| kk_realised (na MW toku všech týmů) | 0,024 | 0,017–0,030 |
| **kk celkem na spread (na MW Fc)** | **0,035** | **0,029–0,046** |

- Při 180 MW: posun spreadu ≈ **+6,3 EUR/MWh na každý tým v plném prodeji**. Při 5–6 prodejcích +35, při 10 prodejcích +60 EUR/MWh.
- Pro `Ŝ_adj = Ŝ − kk·F̂_crowd`, kde F̂ = (N_buy − N_sell)·cap z lag-1 pravidla rivalů, doporučuji **kk ≈ 0,035** (konzervativně 0,028).
- Self-impact: vlastní 180 MW stojí ~180 × 0,027 ≈ 4,9 EUR/MWh. Podporuje to `realised_k = 0,0195` v sizingu.
- **Riziko:** extrapolace 20 → 180 MW (9×) zatím není ověřená. Rivalové se navíc při 180 MW mohou adaptovat a N se změní. Test na 60 MW (3×) je v oddílu 4.

### Protiargument (`sf-crowd-live`, research/crowd_live)
Uvnitř dne vychází sklon rezidua na hodinový tok týmů z křivek −0,0005 ± 0,0042, což fyziku −0,0195 zamítá. Denní sklon tam označili za confounding. Jak to sedí s mými daty:
- Plní prodejci stojí na −500 floor všech 24 h, takže jejich tok se uvnitř dne nemění. Hodinová variace toku z křivek pochází z limitních orderů ostatních a z artefaktů (termické kroky, viz `crowd.md` §5). Je tedy zašuměná a fill limitů je endogenní k DA. Nula uvnitř dne efekt na úrovni dne nevylučuje.
- Moje jediná čistá hodinová variace je náš vlastní fill: −0,036 ± 0,025. Ukazuje spíš na efekt, ale slabě.
- Confounding na úrovni dne by musel korelovat s počtem prodejců i po kontrole znaménka a úrovně D−1 a D−2, rS(D−1) a měsíce. V archivu má confound z lag-1 pravidla opačné znaménko. Vyloučit ho úplně nejde.

**Předregistrovaný test na 60 MW** (cap ×3, stejné týmy a pravidla):
- Pokud jde o mechanismus na MW, na dnech s ≥ 3 plnými prodejci vyskočí rS z +6,0 (při 20 MW) na **≈ +13 až +16**, rozdíl proti dnům bez shluku ≈ 12.
- Pokud jde o confound v EUR, zůstane rozdíl ≈ +4.
- Pooled regrese s dummy cap60: identifikace přichází ze ztrojnásobení Fc.

## 4. Aktualizace z 60MW dat (02:50 CET, 389 dní: 290 @20 MW, 99 @60 MW; `out_v2.txt`, `out_test60.txt`)
WireGuard byl dole 01:00–02:43. Data jsou dotažená přes `fetch_par.py`, 4 team-days z listopadu 2025 vrátily 502.

**Předregistrovaný test: vyšel MECHANISMUS, ne confound.**
| | 20 MW | 60 MW | předpověď mechanismus / confound |
|---|---:|---:|---:|
| rS ve dnech sell≥3 | +6,08 ± 0,61 (n 82) | **+17,44 ± 2,85** (n 8) | +13…16 / ≈ +6 |
| rozdíl sell − none | +6,22 ± 0,98 | **+18,80 ± 3,14** | ≈ +12…18 / ≈ +4…6 |
| rS ve dnech buy≥3 | −1,93 ± 1,76 | **−16,80 ± 1,42** (n 16) | zrcadlově |
| sklon rS ~ Fc + lag | −0,030 ± 0,006 (pooled) | **−0,052 ± 0,007** | stejný / ≈ 0 |
| na plného prodejce | +0,65 ± 0,20 | **+3,42 ± 0,66** | ×3 / ×1 |

- Horse race N proti Fc: Fc vede (−0,059 ± 0,009), N má opačné znaménko (+0,59), než předpovídá EUR svět. Interakce Fc×c60 vychází −0,020 ± 0,008, takže efekt na MW je **při 60 MW větší**, ne menší. Odezva je konvexní: křivka/nerovnováha se zostřuje.
- Rozklad při 60 MW: rD ~ Fc **+0,016 ± 0,012**, v souladu s mechanikou k_DA = +0,0075. rR ~ Fc **−0,036 ± 0,013** je přímý důkaz, že realised se hýbe s pozicemi týmů.
- Celý vzorek: month FE −0,042 ± 0,005, bootstrap 90% CI [−0,053; −0,037], placebo v archivu stále +0,004.
- Náš vlastní fill uvnitř dne (day FE): −0,080 ± 0,025, t 3,3. Naše pozice se počítá do nerovnováhy.
- **Slabina:** jen 8 dní sell≥3 při 60 MW. Buy strana (16 dní) ale ukazuje totéž zrcadlově.

## 5. Finální verdikt (pro 180 MW)
**Efekt je reálný, mechanický a škáluje s MW, mírně nadlineárně.** Teams posouvají DA (malý vliv) i realised (velký vliv).

| | bodově | 90% CI | zdroj |
|---|---:|---:|---|
| kk_DA | 0,0075 | 0,0068–0,0086 | živé křivky; rD@60 +0,016 ± 0,012 nevyvrací |
| kk_realised | 0,044 | 0,033–0,055 | rS@60 minus k_DA; přímo rR@60 0,036 (0,015–0,058) |
| **kk celkem (spread, na MW Fc)** | **0,052** | **0,041–0,063** | rS ~ Fc + lag @60 |

- Doporučení pro `Ŝ_adj = Ŝ − kk·F̂_crowd`: **kk = 0,05**, konzervativně 0,035 (v1 / pooled). Při 180 MW to znamená ≈ **+9 EUR/MWh na každý tým v plném prodeji**. Konvexita naznačuje, že skutečná hodnota při 180 MW může být ještě vyšší, ale extrapolace ×3 změřená není.
- Self-impact: vlastní 180 MW × ~0,05 ≈ 9 EUR/MWh. `realised_k = 0,0195` je spíš podhodnocené.
