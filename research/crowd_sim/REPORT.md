# Crowd sim 180 MW: my + Mixstars + N lag-1 rivalů v jednom clearingu (28. 11. ~23:50 CET)

Otázka: máme na 180 MW nasadit `v2rs_crowd` (Ŝ − kk·F̂), a s jakým kk/N, když nevíme, kolik rivalů dav tvoří a jak se zachovají?

Skripty: `sim.py` (multi-agent clearing, 550 historických dní 2023-07..2024-12) a `mc.py` (720denní MC + regret).
Data jsou v `out/` a nejsou commitnutá. Na hru se nic neposílalo, `bot/` se neměnil a `crowd180/bt.py` se jen importuje.

## Model
- Každou hodinu jdou do historických DA křivek **všechny ordery najednou** (`clear_book`): náš v2rs book (agg20_0.5, 10 orderů), Mixstars proxy a N rivalů. Realised se posune o −k·(součet net všech). PnL_i = net_i·(realised − DA).
- **Mixstars** = rival_proxy fit d: strana = sign(ΣD−1 0–11 + ΣD−2 − 400), pos_h = clip(strana + sign Ŝ_h).
- **Dav**: N týmů, každý hraje 24 h na plnou stranu podle sign(ΣD−1 0–11 + c_i). Prodejní práh c_i je rozložený v [0, −400].
- **Chování rivalů** (týká se Mixstars i davu): `full` = market order L, `half` = L/2, `adapt` = L·min(1, |K|/240), `limit` = limit na DA téže hodiny D−1, `drop` = polovina davu odpadne.
- **Naše varianty**: `base` (v2rs, SF_CROWD_N=0) a `adj<kk>@<N̂>` (= `strategy_v2rs_crowd`, F̂ = N̂·180·sign lag24).
- Parita: N=0 bez rivalů dává 23 921 865, což přesně odpovídá `crowd180` base_180.
- **MC**: 2 000 cest × 720 dní. Bloky po 5 dnech se losují ze stejného kalendářního měsíce a všechny varianty dostávají stejné bloky. Režim L = my ×0,95 a Mixstars ×1,24 (live/hist z rival_proxy).
- **Mezera**: Mixstars 913,7k proti nám 898,2k, tedy −15,6k (`teams?days=all`, 2025-07-05, ještě 20 MW). Při MW-PnL v desítkách milionů je startovní mezera ±20k irelevantní. P(1.) se při G0 ∈ {−20k, 0, +20k} mění o ≤ 0,002.

## Výsledek: náš rozdíl vůči Mixstars (k EUR/den @180)
| svět | base | adj.0075@3 | adj.0075@5 | adj.0075@10 | adj.0175@5 |
|---|---|---|---|---|---|
| N0, k0, Mixstars full | **+10,6** | +8,5 | +6,3 | −1,8 | −7,9 |
| N3, k0, full | **+13,3** | +12,1 | +10,7 | +4,8 | +0,1 |
| N3, k0, drop | **+12,1** | +10,6 | +8,9 | +2,2 | −3,2 |
| N5, k.0075, full | +21,9 | +23,1 | **+23,7** | +23,0 | +20,8 |
| N10, k.015, full | +56,8 | +65,0 | +71,2 | +85,5 | **+90,0** |

**Mechanismus:** dav prodává do stejného DA jako Mixstars, takže ho při N ≥ 5 a k > 0 ničí (Mixstars při N10 a k 0,015 vychází −48k/den). Tam vyhráváme v každé variantě. Kontra-obchodování (adj) v těchto světech přidá PnL, ale zároveň vrací DA zpět a Mixstars tím pomáhá. Kritický je svět **bez davu nebo s malým davem**. Tam adj platí za fantomový F̂ a mezera se zúží.

## Regret matrix: P(1.) v režimu L (G0 = 0)
| naše volba | N0 k0 full | N0 k.0075 full | N3 k0 full | N3 k0 drop | N5 k.0075 full | N10 k.015 full | **E (prior)** | **min** | E PnL 720 d |
|---|---|---|---|---|---|---|---|---|---|
| **base (nic)** | **0,60** | **0,79** | **0,95** | **0,86** | 1,00 | 1,00 | **0,955** | **0,60** | 19,7M |
| adj0.0075@3 | 0,39 | 0,57 | 0,87 | 0,73 | 1,00 | 1,00 | 0,913 | 0,39 | 20,3M |
| adj0.0075@5 | 0,25 | 0,37 | 0,76 | 0,57 | 1,00 | 1,00 | 0,873 | 0,25 | **20,7M** |
| adj0.0075@10 | 0,03 | 0,05 | 0,35 | 0,17 | 1,00 | 1,00 | 0,756 | 0,03 | 20,4M |
| adj0.0175@3 | 0,07 | 0,13 | 0,54 | 0,31 | 1,00 | 1,00 | 0,800 | 0,07 | 20,5M |
| adj0.0175@5 | 0,00 | 0,01 | 0,16 | 0,05 | 1,00 | 1,00 | 0,685 | 0,005 | 18,8M |
| adj0.0175@10 | 0,00 | 0,00 | 0,00 | 0,00 | 0,78 | 1,00 | 0,340 | 0,00 | 8,9M |

Max regret v P(1.) přes všech 57 světů (N × k × mód): **base 0,00**, adj0.0075@3 0,22, @5 0,42, ostatní 0,7–1,0.
Prior světů: N {0: 0,15, 3: 0,30, 5: 0,35, 10: 0,20}, k {0: 0,40, 0,0075: 0,35, 0,015: 0,25}, mód {full 0,35, adapt 0,20, half/limit/drop 0,15}.
V režimu H je base 1,00 všude. Úplné tabulky: `out/mc_table.csv`, `out/regret_*.csv`, `out/matrix_*.csv`.

## Doporučení
**Na 180 MW nenasazovat `v2rs_crowd`, nechat SF_CROWD_N=0 (v2rs).** Base má nulový max regret v P(1.) a nejlepší nejhorší případ (0,60 proti 0,39 a níž). Ve všech světech, kde by adj pomohl (N ≥ 5, k > 0), vyhráváme i bez něj s P = 1,00, protože dav sám poráží Mixstars. Adj zvyšuje očekávanou PnL o ~1M (adj0.0075@5), ale na pořadí to nemá vliv. Pokud by koordinace přesto chtěla maximalizovat PnL, je nejméně škodlivý adj0.0075@3 (E P(1.) −0,04, min 0,39).

Výhrady: Mixstars proxy používá znaménko našeho Ŝ (γ=1), takže je s námi korelovaný víc než ve skutečnosti. Pokud Mixstars na 180 MW škáluje rozumněji (half nebo limit), je pro nás situace lepší, ne horší. Leden až červen pochází jen z roku 2024. Dav je modelovaný jen jako lag-1 plná strana. Adaptivní kontrarián, který by hrál proti davu jako my, v modelu není.
