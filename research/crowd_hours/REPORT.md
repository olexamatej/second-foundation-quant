# Crowd hours: hodinová struktura toku ostatních týmů a pravidlo „neškodit si“ (29. 11. ~00:40 CET)

**Verdikt pro 180 MW: KILL.** Pravidlo „v hodinách s predikovaným tokem davu na naší straně zmenšit q“ nenasazovat.
Kritérium (stanovené předem): nasadit jen pokud (a) P(1.) v režimu L není v žádném světě horší než base o > 0,02 a (b) live replay při m = 1 má ΔPnL > 0 s t ≥ 2. Neplatí ani jedno: v sim cut snižuje min P(1.) z 0,60 na 0,41 (cutda) / 0,16 (cuthalf) a v live replay má t −1,8 až −3,9.

Read-only. Na hru se nic neposílalo, `bot/` je beze změny, žádný kandidát v bot/ nevzniká (KILL). Data v `cache/` a `out/` jsou gitignored.
GET pomocí herního klíče byl odepřen, proto jsou hodinové křivky jen z cache `research/scripts/live_impact/cache` (01-01..05-15, vše 20 MW). Pro 60MW dny existuje jen `/api/teams/day` (denně).

## 1. Tok ostatních po hodině × dni × straně (`flow.py`, 135 dní, 3 240 h, UTC)
others = buy_mkt (cap 1200, odhad) + buy_lim − sell_mkt (≤ −489) − sell_lim. Náš fill je odečtený od limitní strany.
| řada | průměr MW/h | sd | corr profilu 1./2. pol. / lich./sud. | rozptyl: hodina / den | OOS R² vs 0 (lag 2): lvl / hm / **ew** | ew vs lvl |
|---|---|---|---|---|---|---|
| others | −53 | 161 | 0,88 / 0,97 | 0,09 / 0,66 | 0,27 / 0,16 / **0,34** | +0,10 |
| market | −16 | 88 | 0,84 / 0,94 | 0,08 / 0,63 | 0,16 / 0,08 / 0,23 | +0,08 |
| limit | −38 | 92 | 0,89 / 0,95 | 0,08 / 0,58 | 0,28 / 0,18 / 0,33 | +0,07 |
- **Tvar je stabilní, hladina driftuje.** Dav nakupuje v 06–07 a 17 UTC, jinak prodává, nejvíc v noci a ve 20–23 UTC. Měsíční hladina: leden +55, duben −185 MW/h. Proto expanding průměr (hm) selže a EWMA s poločasem 7 dní je nejlepší (R² 0,34; lag 1 dá 0,37). Samotná hodinová složka nad hladinu přidá jen +0,07..+0,11 R².
- Posledních 14 dní (05-02..05-15): F̂ = −172..−183 v noci, −13/−4 v 06–07, +18 v 17 h, −154..−183 ve 21–23 h.
- 60 MW (`teams/day`, 3 úplné dny s `implied_avg_mw`): čistý tok ostatních +315 / +463 / +435 MW, tedy 5–8 × cap (při 20 MW 6,5 ×). **Dav škáluje v MW s limitem.** Evidence je tenká (n = 3).

## 2. Stejná strana jako my a cena impactu (live 20 MW, 2 283 hodin s fillem)
- Dav je na naší straně v **83 % hodin** s fillem, průměrně W = +169 MW. Hodinově je to 73–93 %, nejméně 22–03 UTC.
- DA náklad (0,0075 EUR/MWh/MW · W · q): **355 EUR/den**, čistě 324 EUR/den, což je 7 % live PnL 4,6k/den. Při 180 MW a davu ×9 je to lineárně ×81, tedy **~26–29k EUR/den**.
- **Hodiny, kdy je dav s námi, jsou ale naše nejlepší.** Realizovaná hrana side·spread podle F̂·side: ≤ −100: +2,6; −100..0: +6,9; 0–50: +14,0; 50–100: +22,0; 100–200: +18,4; > 200: +1,7 EUR/MWh (n = 153). Dav s námi sdílí signál. Řezat q tam znamená řezat nejlepší hodiny. Propad nad 200 MW je jediný náznak „přeplněnosti“, ale je in-sample a nekontrolovaný.

## 3. Kandidát „neškodit si“ (nikdy neotáčí stranu)
W_hat = max(0, side·F̂_h), kde F̂ je EWMA hl 7 d toku ostatních ≤ D−2. Dvě předem zvolené varianty, nic se neladilo:
- `cutda`: q' = q − KDA/(2K0)·W_hat ≈ q − 0,19·W_hat (optimum, pokud dav hýbe jen DA),
- `cuthalf`: q' = q − 0,5·W_hat (optimum, pokud hýbe spreadem jako náš K0).

### 3a. Historie (`sim_hours.py` + `summ.py`, 550 dní, 180 MW, engine crowd_sim)
Dav je složený z lag-1 členů celého dne a „hb“ členů na hodinovém biasu (znaménko 60denního průměru hodiny), vše market orders 180 MW, plus Mixstars proxy. Svět „vanish“ = dav zmizí od 2024-04-01 a F̂ se učí z toku (EWMA).
Tabulka uvádí Δ vs base v k EUR/den (NW t) a P(1.) v režimu L (2 000 × 720 dní, G0 = 0):
| svět | k | base P(1.) | cutda Δ (t) / P(1.) | cuthalf Δ (t) / P(1.) |
|---|---|---|---|---|
| bez davu | 0 | **0,60** | −1,3 (−3,7) / 0,41 | −3,5 (−3,8) / 0,16 |
| bez davu | 0,015 | 0,90 | −0,6 (−1,8) / 0,83 | −1,7 (−2,0) / 0,61 |
| hb5 | 0 | **0,90** | −11,4 (−4,0) / **0,03** | −13,8 (−4,2) / 0,01 |
| lag5 | 0 | 1,00 | −6,5 (−3,2) / 0,57 | −12,6 (−3,6) / 0,11 |
| lag5hb3 | 0 | 1,00 | −7,8 (−3,2) / 0,68 | −11,9 (−4,0) / 0,36 |
| lag5hb3 | 0,015 | 1,00 | +9,3 (+4,3) / 1,00 | +9,8 (+3,7) / 1,00 |
| lag10hb5 | 0,015 | 1,00 | +16,8 (+6,4) / 1,00 | +17,0 (+6,0) / 1,00 |
| vanish | 0 | 0,95 | −3,6 (−3,5) / 0,58 | −7,4 (−4,4) / 0,16 |
| vanish | 0,015 | 1,00 | +2,9 (+2,5) / 1,00 | +2,6 (+1,4) / 1,00 |
- Cut přidá PnL jen ve světech s realised k ≥ 0,015 a velkým davem. Tam už base vyhrává s P = 1,00, takže **pořadí se nezlepší**.
- Bez realised efektu (k = 0) cut ztrácí 1–14k/den. Limitní žebřík už DA posun davu chrání a cut jen bere fill v ziskových hodinách. Cut zároveň zlepšuje Mixstars (hb5 k0: Mixstars 25,1 → 26,5k/den), protože jim ubereme impact.
- Plná tabulka (18 světů × 3 varianty): `out/sim_summary.txt`.

### 3b. Live replay (`replay.py`, 58 dní 03-15..05-15 s logovaným Ŝ/D̂, tok davu ×m nad naměřený)
Δ vs base v k EUR/den (t). Poslední sloupec je Δ(my − Mixstars) pro cutda / cuthalf:
| L | kR | m | base | cutda | cuthalf | Δ mezery |
|---|---|---|---|---|---|---|
| 60 | 0 | 1 | 8,9 | −4,2 (−2,8) | −8,8 (−3,2) | −4,3 / −9,0 |
| 60 | 0,0195 | 3 | 0,9 | −2,3 (−0,9) | −2,5 (−0,9) | −3,0 / −3,3 |
| 180 | 0 | 0 (dav zmizel, fantom F̂) | 27,2 | −4,2 (−2,9) | −11,0 (−2,9) | −4,5 / −11,9 |
| 180 | 0 | 1 | 24,0 | −3,7 (−2,6) | −9,7 (−2,6) | −4,0 / −10,6 |
| 180 | 0,0195 | 1 | 16,6 | −2,4 (−1,8) | −6,9 (−1,9) | −3,6 / −9,9 |
| 180 | 0 | 9 | −0,1 | −4,7 (−0,8) | −4,6 (−0,7) | −5,9 / −6,0 |
| 180 | 0,0195 | 9 | −47,5 | **+34,2 (+5,1)** | +38,4 (+5,1) | +29,7 / +33,4 |
Jediný kladný svět (dav ×9 a plná realised fyzika 0,0195 na hodinové úrovni) je ten, který crowd_live uvnitř dne zamítá (day-FE −0,0005 ± 0,0042). Pokud by platil, je to práce pro adj/kontra variantu (crowd180, crowd_sim), ne pro cut.

## 4. Co z toho plyne
- KILL pro cut i pro posun limitu podle hodinového toku. Limitní žebřík v2rs už DA část pokrývá a hodiny s davem na naší straně jsou informačně nejlepší.
- Revize jen pokud crowd_mech na 60 MW potvrdí realised k ≥ 0,015 **na hodinové úrovni** (day-FE). Ani pak cut nezvýší P(1.), protože base už je v těch světech 1,00.
- Nástroj `flow.py` je použitelný jako monitor, ale v 60/180MW fázi potřebuje čerstvé křivky. Jejich fetch vyžaduje herní klíč (`research/scripts/live_impact/fetch.py`), ten tomuto vláknu nebyl povolen.

## Soubory
- `flow.py`: tok po hodinách (market/limit, strana), `--days N` profil + F̂ na další den, `--report`, `--self-check` (7 testů, PASS).
- `sim_hours.py`, `summ.py`: historie s hodinovým davem a P(1.). `replay.py`: live replay.
