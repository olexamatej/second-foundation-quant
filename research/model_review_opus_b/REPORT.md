# Nezávislá review live bota (model_review_opus_b)

Revidovaný kód: `86645c3` (master po `git pull --rebase`). Do 499ea0f se `bot/` nezměnil (`git diff --stat 86645c3 HEAD -- bot/` je prázdný).
Data: lokální `runs/live/pnl.jsonl` do sim 2028-01-21, `data/`, `/tmp/sf_r3x`. Žádné VM ani game API, `bot/` jsem neupravoval.
Skripty a výstupy jsou v tomto adresáři: `live_pnl.py`, `u60_anatomy.py`, `field.py`, `jump_slope.py`, `shape_slope.py`, `shat_slope.py` a jejich `out_*.txt`.

## 1. Verdikt

Architektura je v principu správná: nabídková křivka kolem E[R] a fundamentální odhad nerovnováhy dávají smysl a live výsledek je silný.

- U60 (2a9c2b4) za 118 sim dní dělá **+33.1k EUR/den, t 4.31**.
- Bez top 5 dní je to +23.8k, každý měsíc je kladný (nejslabší 2027-11 s +13.2k).
- Od 09-17 porážíme celé pole zhruba 3–4× (field.py).

Jak byla jednotlivá čísla získána, ale většinou nepodporuje jejich konkrétní hodnoty:

- 2a9c2b4 ladil zhruba 11 parametrů na stejných 710 dnech. Jediné čisté OOS mělo 25 dní a dalo +1.2k (t 0.18).
- Velikostní knoby (β, jump 20→80, α) vždy „vyhrají“, protože při malém K test měří jen znaménko a páku, ne optimum.

Unified vrstva (`strategy_rhat_mm.py:623`) převádí MW signály na posun centra přes α·q:

- Posun na z u jumpu je 3–6× větší než měřený prediktivní sklon spreadu (`out_jump_slope.txt`).
- U shape14 je posun 5–12× větší (`out_shape_slope.txt`).
- Ŝ se počítá dvakrát: přes r̂ i přes q. Jeho skill v r3 klesl na β ≈ 0.11, t 1.2 (`out_shat_slope.txt`).

Zisk je soustředěný v hodinách s |R−DA| > 40, odkud pochází zhruba 31k z 33k za den. Bot je tedy směrová sázka s velkou pákou, ne market making:

- Malé spready dávají zhruba 0.
- Ztrátové dny jsou celodenní směrový omyl (průměrná netto pozice ±110 MW proti spreadu), ne špičky.

Řada knobů a komentářů ve `strategy.py` je pod unified mrtvá, protože hýbou jen cenami v ladderu, který unified zahazuje:

- v2rs OFF/FRAC, H13, Saturday, HB14 a v2rd bias.
- NIGHT_OFF je fakticky obejitý: noc obchoduje plný 180 MW MM.

Tyto knoby by ožily jen ve fallbacku, který nikdo netestoval. Doporučení: **nic live neměnit naslepo**. Výsledek je skutečný, ale připisování zisku jednotlivým knobům je slabé. Největší očekávané zlepšení je v „poctivém“ centru (test 1 níže), nikoli v dalším ladění velikostí.

## 2. Knoby

Sloupec „OOS?“: walk-forward nebo hold-out vs in-sample (IS). Síla důkazu: silná / střední / slabá / žádná.

| knob (soubor:řádek) | hodnota | jak získán | OOS? | síla důkazu | riziko |
|---|---|---|---|---|---|
| unified MM celkově (rhat_mm `decide_unified` :552) | live od 09-11 | 2a9c2b4, ~11 parametrů na 710 dnech (audit_2a9c2b4) | IS; čisté OOS 25 d +1.2k (t 0.18) | **silná až post hoc**: live 118 d, t 4.31, ex5 +23.8k | max DD −406k, nejhorší den −163k, sd 83k/den |
| α `RHAT_UNIFIED_ALPHA` (strategy.py:120) | 0.60 | grid 0.55/0.60 IS | OOS 0.60 vs 0.55 = −1.0k/den | slabá | pouze páka: NEW ≈ U55 × 1.48 při stejném Sharpe |
| ladder `M_START/M_END/POWER` (rhat_mm) | 8 / 44 / 1.5 | IS grid | OOS se znaménko otáčí (−2.1k, leave-one-out) | slabá | konvexita dává většinu objemu na vzdálené offsety |
| noční jump `JUMP_MW_PER_Z_NIGHT` + `EXTRA_NIGHT` (strategy.py:91, rhat_mm) | 40 MW, +25 EUR/z | opp180_jump, live 80/40 | ano: kladné ve všech érách včetně archivu; sklon 4–9 EUR/z, t 1.7–5.8 | **silná** (znaménko) | posun 49 EUR/z vs sklon ~9, tedy cca 5× |
| denní jump `JUMP_MW_PER_Z` (strategy.py:90) | 80 MW | opp180_jump, bootstrap c* > 80 | archiv −590/−719, r1 slabé; OOS r3 04-06 ex5 −496; rev_jumpsize na čerstvých datech: 0.5x +4.2k, 1.5x −5.6k | střední (jen herní režim) | posun 48 EUR/z vs sklon 3.6–14; nese tail dny −100..−213k |
| večer `EXTRA_EVE` | +12 EUR/z | 2a9c2b4 IS | leave-one-out drží znaménko | slabá až střední | malé |
| load jump `LOAD_F2` | −6, SD 1200 | 2a9c2b4 IS | leave-one-out drží znaménko | slabá až střední | malé |
| shape14 `SHAPE_MW_PER_EUR` (strategy.py:72-73) | 2.0, 14 d | live180_incr, adaptive_buckets Tier A | r3: +2.7k, t 2.9; pre-r3 −0.2k | střední (jen r3 režim) | posun 1.2 EUR/EUR vs sklon 0.09–0.24, tedy 5–12× |
| `SIZE_BETA` (strategy.py:59) | 0.025 | 74 d proxy, t 0.4 (posledních 14 d t 1.9) | ne; pre-r3 preferuje 0.05 (t −3.3) | **žádná** | Ŝ se počítá dvakrát; skill Ŝ v r3 β 0.11, t 1.2 |
| `THERMAL_MERIT` | True | d8beb44, 550 d walk-forward na archivu, t 3.0–3.4 | ano, jen archiv | střední | live éra neověřena |
| `HOLIDAY_LOAD_ADJUSTMENT` | −334.5 MW | 68c4430 „operator override … t=0.08 (NOISE)“ | ne | **žádná** | malé (pár dní v roce) |
| drift v2rb K/HL/CAP | 0.5 / 10 / 15 | historické | nejasné | slabá | vstupuje do Ŝ, tedy do q |
| `RHAT_MM_JUMP`, `RHAT_BLEND`, `QMAX_MW`, `FUEL_LIMITS`, `WIND_LEVEL` | off | — | — | — | žádné |
| v2rs OFF/FRAC, H13 WEAK_S/OFF, `SATURDAY_WEAK_BUY_NO_EXTRA`, `HOUR_BIAS_DAYS` 14, v2rd DA bias | aktivní v kódu | různé testy na book světě | — | **mrtvé pod unified** (mění jen ceny) | ožijí ve fallbacku (strategy.py:501-511) jako netestovaná kniha |
| `NIGHT_OFF_UTC` (strategy.py:45) | range(6) | starší | — | **obejitý**: unified obchoduje noc plnými 180 MW | komentář klame |
| `BUY_OFF_UTC` (strategy.py:65) | prázdný | live180_incr ho vrátil zpět | — | — | — |

Poznámky k tabulce:

- **Proxy vs re-clear.** Re-clear byl použit u jumpu, u 2a9c2b4 a u β 0.10. Pouze proxy bylo u β 0.05/0.025 a u holiday.
- **Srovnání vůči tehdy živé knize.** Většinou ano. Zisk rhat-mm se ale měřil vůči e2fc631, ne vůči živé 98f4864. Čísla R2 v audit_rhatu055 nafoukl cap-180 kontrafaktuál: při skutečných capech je R2 −2.8k.

## 3. Top 5 rizik

1. **Posun centra je mnohonásobně větší, než prediktivní sklony podporují.** Týká se jumpu i shape (`bot/strategy.py:72-73,90-91` × `bot/strategy_rhat_mm.py:623-624`).

   | blok | posun live (EUR/z) | sklon r3 (EUR/z) |
   |---|---:|---:|
   | 00-05 | 49 | 8–9 |
   | 06-11 | 48 | 12–14 |
   | 12-17 | 24 | 9–13 |
   | 18-23 | 12 | 5–6.5 |

   U shape14 je posun 1.2 EUR/EUR proti sklonu 0.09–0.24. Denní noha jumpu v archivu (2023-24) neexistuje a čerstvá data říkají, že menší D je lepší (`research/rev_jumpsize`).

   Při stejné hrubé expozici to znamená nákup tranší se záporným edge. Páka je tu realizovaná špatným vycentrováním místo velikostí.

   Výhrada: sklon je univariátní a průměrný. Je to hypotéza pro test 1, ne prokázaná ztráta.
2. **Parametry unified jsou in-sample a OOS je nereprodukovatelné.**
   - 2a9c2b4 ladil zhruba 11 knobů na 710 dnech. Čisté OOS mělo 25 dní a dalo t 0.18, ex5 −12.9k (`research/audit_2a9c2b4`).
   - Ladder 8/44 se v OOS otáčí a α 0.60 je proti 0.55 v OOS −1.0k.
   - Ladící skript `exp_beat_els.py` neexistuje nikde. Zbylých 7 citovaných `/tmp` skriptů existuje, ale v repu je jen `h2h3.py`.
3. **Tail je denní směrový omyl při plné páce 24 h.**
   - Unified posílá oboustranný ladder 180 MW na všech 24 hodin: `orders=480`, žádný noční filtr (`strategy_rhat_mm.py:634-643` vs `strategy.py:45`).
   - Nejhorší dny drží celodenní netto ±79–127 MW proti spreadu: 10-17 −163k, 11-30 −133k, 11-29 −111k, 01-07 −103k (`out_u60_anatomy.txt`).
   - Hodiny téhož dne jsou korelované, takže riziko je na úrovni dne. Max DD −406k (12 dní průměrného zisku).
   - Neexistuje žádný denní limit ani snížení páky při nejistém r̂.
4. **Pod unified jsou mrtvé knoby a fallback není otestovaný.**
   - v2rs OFF/FRAC (+20 EUR), H13, Saturday, HB14 a v2rd DA bias mění jen limitní ceny, které `decide_unified` zahazuje. Zůstává jen netto q.
   - Když unified vrátí None (`bot/strategy.py:501-511`), obchoduje se úplně jiná kniha (book 80/40 s těmito knoby), kterou nikdo nesrovnal s U60.
   - Komentáře ve `strategy.py:31-137` vyvolávají falešný dojem, že tyto knoby živě působí. Kvůli tomu vznikají výzkumné větve, které měří mrtvé parametry.
5. **Reprodukovatelnost a slabé změny bez důkazu.**
   - β 0.025 má 74 dní proxy a t 0.4. Pre-r3 preferuje 0.05 (t −3.3).
   - Holiday je „operator override, t 0.08“.
   - Kolem 24 změn live logiky proběhlo za 4.5 h wall-clock, některé z nich reverty.
   - `runs/live/shat_final.jsonl` byl přepsán kopií z VM a začíná až 2027-04-05. Loadery jako `research/opp180_jump/eval.py` tak tiše ztrácejí r3 Ŝ před 04-05: viz 0 dní pro r3 ≤ 03-31 v `out_shat_slope.txt`.
   - Skill Ŝ v r3 klesl (r1 β 0.62, t 5.2 → r3 04-06 β 0.11, t 1.2), přesto Ŝ vstupuje do centra dvakrát.

## 4. Tři levné testy

1. **„Poctivé“ centrum.**
   - Walk-forward regrese R − r̂ na [Ŝ, shape14, z × hodinový blok, jlz], expanding okno a refit měsíčně.
   - Live centrum nahradit r̂ + fitted a ladder zpřísnit tak, aby průměrné |q| bylo stejné jako u U60 (~87 MW).
   - Re-clear na křivkách proti U60 od 09-11. Kritérium Tier A: z ≥ 2 a ex5 > 0 v obou polovinách.
   - Odpoví na otázku, zda páka přes špatné vycentrování stojí peníze.
2. **Velikost denního jumpu na post-09-21 křivkách.** D 0.5x / 0.75x / 1x a noc 40 → 60, při stejném α, re-clear. Podle opp180_jump Tier A, s worst day a ex5 po érách.
   - Čerstvá data už ukazují 0.5x +4.2k. Bez paired testu na delším okně nic nepřepínat (memory: žádné flipy na recent window).
3. **Parita fallbacku a ladder sanity.**
   - (a) Přehrát posledních 118 dní s vynuceným fallbackem (unified → None) a změřit, co by fallback stál.
   - (b) Na samotných live-éra datech porovnat ladder 12/62 proti 8/44 a α 0.55 proti 0.60.
   - Levné, odhalí, zda je fallback bezpečný, a uzavře dva IS knoby.
