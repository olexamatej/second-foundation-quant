# Live progress a soupeři (read-only, ~22:40 CET, data z VM do 05-05)

Skripty: `analyze.py` (fáze, rozklad po hodinách, výstup `analyze_out.txt`) a `crowd_recent.py` (tok ostatních z DA křivek, `crowd_out.txt`). Vstupy jsou kopie z VM runs/live v /tmp/sfl.

## 1. Leaderboard (k EUR; us / Mixstars / Els)
- 02-02: 249,7 / 200,0 / –. Náš největší náskok, +49,7k.
- 02-13: 303,7 / 291,7 / –. Náskok spadl na +12k.
- **02-13 → 02-27: my +50,9k, Mixstars +119,8k. Za 14 dní jsme ztratili 69k, tady se pořadí rozhodlo.** 02-16 nás Mixstars předjeli.
- 02-27 → 03-23: my +2,9k, Mixstars −12,3k (dorovnali jsme 15k). Ztráta celého pole, nejde o nás.
- **03-23 → 05-03: my +252,7k, Mixstars +252,6k, Els +288,2k.** S Mixstars stejné tempo, Els je o +35k rychlejší (6,3k/den proti našim 6,2k a Mixstars 5,2k na intervalech, kde jsou vidět všichni tři). Els nás předjeli 04-17.
- 05-03: 610,3 / 651,8 / 607,0, jsme 2. Mixstars mají +41,5k. Rozdíl denních přírůstků my − Mixstars má sd ~7,7k/den při 20 MW. Při 180 MW to je ~70k/den, takže 41,5k je méně než 1 sd jednoho dne.

## Proč 02-13..02-26 (v2)
- hit 0,66, ale capture jen 0,17 oracle (20 MW × |spread|), tedy 3,3k/den proti 7,6k/den v lednu.
- Ztráta je z nevyplněných správných sellů: sell fill 0,36, ušlo **7,2k/den, ~101k za 14 dní**. Špatná strana stála 4,0k/den, stejně jako v lednu.
- Konkrétní dny: 02-21 a 02-22 (spread −49/−43, 24/24 sell, fill 0,42/0,29) a 02-15/02-17 (spread −35/−16, my nakupovali).
- Mixstars za stejných 14 dní +8,6k/den. Objem to nebyl, protože při 20 MW má každý tým max 20 MW na hodinu.

## 2. Ostatní týmy
Data z DA křivek, 30 dní 01-14..02-12 (novější křivky v cache nejsou, fetch potřebuje klíč). Termické kroky nad 20 MW jsem vyřadil.
- Limitní tok ostatních: průměr −35 MW (sd 77). V noci 20–05 UTC −57 až −98 MW (sell), 06–08 UTC +18 až +29 MW.
- K tomu buy za cap 1200 odhadem ~+60 MW/h, celkem tedy +26 MW.
- Se znaménkem spreadu se limitní tok shoduje jen v 0,51 případů (náš 0,66), corr 0,24. S naší stranou se shoduje v 0,56 případů, včetně cap v 0,75.
- Dny s velkým spreadem: celý dav dohromady +26k/den, tj. ~1,3k na tým, my 11,3k. Mixstars v anonymních křivkách oddělit nejde.
- **Závěr:** velký Mixstars-like tok proti nám ani objemová výhoda v datech nejsou. Mixstars vyhráli rozhodnuté období fillem/směrem v únoru, od 03-23 nemají edge.

## 3. Náš progress
| fáze | dní | PnL/den | capture | hit | podíl buy | fill buy / sell | ušlo nevyplněním (správná strana) | špatná strana |
|---|---|---|---|---|---|---|---|---|
| v2rs 03-29..04-28 | 31 | 7,65k | 0,38 | 0,64 | 14 % | 0,62 / 0,86 | 1,7k/den | 4,2k/den |
| v2rs + solar 04-29..05-05 | 7 | 6,52k | 0,35 | 0,64 | 57 % | 0,86 / 0,72 | 2,1k/den | 3,6k/den |

- v2rs před solarem: buy hit 0,46, celkem −2,2k. Sell hit 0,67, +240k.
- Se solarem (průměrný spread +11,6): buy hit 0,69, +40,8k; sell hit 0,58, +4,9k.
- Big-|spread| dny (horní kvartil) mají capture 0,52, ostatní 0,31.
- Nejslabší hodiny: 06 a 18 UTC (hit 0,55, fill 0,67/0,60) a 17 UTC (PnL nejnižší).

## TOP 3 hypotézy pro 04:00 / 180 MW
1. **Neškrtat riziko (proti conf/shrink).** Edge na MW máme stejný jako Mixstars a jen o málo horší než Els. Ztráta 41,5k je při 180 MW zhruba 0,6 sd rozdílu jednoho dne. Pro P(1. místo) je výhodnější plná expozice (v2rs, ½ knihy +20) než menší variance za cenu PnL: conf stojí 0,9M/550 d, t −1,8.
   - Očekávaný efekt: nulový na EV. P(1.) neklesá, při shrinku by klesla.
   - Test: Monte Carlo z párových denních rozdílů 03-23..05-03 (sd 7,7k × 9), P(dohnat 41,5k) pro N dní 180MW kola při plné expozici a při conf (σ −20 %, μ −1,6k/den).
2. **Tok davu se při 180 MW škáluje a v realised dává hodinový posun.** Den 06–16 UTC: dav je net ~+85 MW (cap + limit). Při 9× by to bylo −0,0195·770 ≈ **−15 EUR/MWh**, tedy pro sell výhodně a pro naše buy 06–08 UTC škodlivě. Noc 20–23 UTC net −30 až −40 MW, posun ≈ +5 až +7 EUR proti sellům.
   - Očekávaný efekt: buy hodiny 06–08 při 180 MW o ~15 EUR/MWh horší. Vynechat je ≈ +2–8k/den, pokud se hypotéza potvrdí.
   - Test po 00:00 (60MW kolo, ×3): nejdřív čerstvé křivky přes `live_impact/fetch.py` (spouští ten, kdo má klíč), pak `crowd_recent.py` po hodinách. Projde, pokud je limitní a cap tok ≈ 3× profil z 20 MW a sklon reziduum realised ~ team_net je ≈ −0,02 (sekce Crowd). Pokud ano, pro 04:00 Ŝ_adj = Ŝ − 0,0195·F̂_h.
3. **Nevyplněné správné hodiny jsou soustředěné v hodinách 07, 08, 12, 13, 17 a 18 UTC.** Ušlo tam 4,4–7,4k za 38 dní na hodinu, proti ≤ 3k jinde. Hodiny 06 a 18 mají i nejnižší hit (0,55).
   - Hypotéza: tady je limit off-center, takže +offset jen v těchto 6 hodinách by měl vyjít líp než celá kniha (+10 celé knihy dalo t −1,8).
   - Očekávaný efekt: malý, +0,5–1k/den při 20 MW. Při 180 MW nejisté kvůli self-impactu.
   - Test: `research/aggr/h1_hist` s maskou hodin {7,8,12,13,17,18}, +20, 550 d @180. Projde při t > 1 a nehorším maxDD. Jinak nic neměnit; před freeze reálně stihnout jen tento test.
