# Stihne soutěž Vánoce 2028?

**Poslední plánovaná aukce vychází na 11. listopadu 2028.** V neděli 29. 11. 2026 v 07:37:25 CET hlásila burza otevřené kolo 1344 pro dodávku 5. 9. 2028. Začalo v 07:37:20, uzávěrku mělo v 07:37:40 a konec hry byl naplánovaný na 08:00 CET. Při jednom dodacím dni za 20 sekund má poslední kolo začít v 07:59:40. Na dodávku 24. 12. by přišla řada až v 08:14:00, o 14 minut po konci. Výpočet předpokládá pokračování současného tempa a harmonogramu. [Stav burzy, GET s týmovým klíčem](https://hackathon.ana.secfo.dev/api/game/status) · [Harmonogram pořadatele](../../kit/03_competition-start.md#schedule-and-rules)

## Co se stalo o předchozích Vánocích

Za každý rok jsme porovnali všech 72 hodin od 24. do 26. prosince UTC s 216 hodinami ve stejných dnech týdne o jeden, dva a tři týdny dříve. Tabulka ukazuje průměry z odehraných živých kol. Spread je vypořádací cena minus aukční cena. Chyba předpovědi je skutečná nepružná spotřeba minus průměr čtyř poskytovatelů.

| Simulovaný rok | Spotřeba o svátcích oproti srovnávacím dnům | Chyba předpovědi o svátcích | Vánoční spread | Spread ve srovnávacích dnech | Data |
|---|---:|---:|---:|---:|---|
| 2025 | +607 MW | +547 MW | +28,63 €/MWh | +11,21 €/MWh | [Hodinová data](https://sf.krejzac.cz/api/weather?source=live&start=2025-12-03&end=2025-12-26) |
| 2026 | −525 MW | +60 MW | −14,09 €/MWh | +30,30 €/MWh | [Hodinová data](https://sf.krejzac.cz/api/weather?source=live&start=2026-12-03&end=2026-12-26) |
| 2027 | +240 MW | +185 MW | +31,55 €/MWh | −18,51 €/MWh | [Hodinová data](https://sf.krejzac.cz/api/weather?source=live&start=2027-12-03&end=2027-12-26) |

Samotný 25. prosinec měl průměrný spread postupně +26,79, −78,47 a +18,55 €/MWh. Kalendářní short by na úrovni cen trefil směr jen v jednom ze tří let. Kontrola zohledňuje den v týdnu, počasí a změny ve složení aukce se mezi obdobími liší. Pro PnL by byly potřeba skutečně přijaté objemy a ceny po započtení dopadu našich objednávek. [Pravidla vypořádání](../../kit/02_game-description.md#the-market)

## Co z toho plyne pro zbývající aukce

Do konce hry podle stejného propočtu spadají 28. září (začátek aukce v 07:45 CET), 3. říjen (07:46:40) a 28. říjen (07:55). Jsou to svátky v česko-německém kalendáři používaném v týmovém výzkumu. Vánoční výsledky nedávají důvod měnit kvůli těmto datům směr nebo velikost nabídky. I dřívější samostatný test korekce poptávky na pěti jiných svátečních a navazujících dnech při limitu 60 MW neprošel rozhodovacím prahem. [Kalendář výzkumu](https://github.com/olexamatej/second-foundation-quant/blob/9d2a50af788658c5b3f983c4e3d45dd20f732507/research/adaptive_buckets/build.py#L41-L47) · [Výsledek dev testu při K = 0,02](../../runs/summary/20261129T035509Z_dev_grid_thermal_demand_pinned_ladder_demand_a8efe4.json)

Aukce již zohledňuje očekávanou spotřebu. Pro obchod je podstatné, zda se před uzávěrkou dá předvídat chyba tržní předpovědi a zda po ní zbude výnos i po dopadu našich objednávek. Vánoce mají ve zkontrolované verzi selektoru nulovou explicitní korekci. Nasazení na týmovém stroji se z veřejných dat ověřit nepodařilo. V kitu pořadatelů není popsána zvláštní vánoční výplata. [Selektor](https://github.com/olexamatej/second-foundation-quant/blob/9d2a50af788658c5b3f983c4e3d45dd20f732507/bot/strategy.py#L327-L351) · [Popis trhu](../../kit/02_game-description.md) · [Datová příručka](../../kit/05_data-reference.md#outlook-and-fundamentals)
