# SF hackathon: pasti a chyby

Přeneseno z note-mcp `sf-pitfalls` (28. 11. 2026, 20:22 CET). Každý bod: co se stalo, proč to vadí, co dělat.

## Provoz

1. **Dva order writery.** Ve 20:10 CET poslal druhý stroj (Hetzner, `sf-harness live`, `spread_blend`) knihu: 24 orderů, revize 2.
   Náš bot ji ve 20:15 nahradil (revize 3, pak 4). Server bere jen poslední knihu, dva boti si ordery přepisují.
   → Ordery posílá jen služba `sf-bot` na hlavním stroji. Na Hetzneru nic nespouštět.
2. **Bot umřel s koncem agentního turnu.** `setsid nohup` z agentního shellu nepřežil; 20:15–20:19 neběželo nic.
   → Spouštět jen přes `systemd-run --user --unit=sf-bot`. Kontrola: `systemctl --user is-active sf-bot` a čas posledního řádku
   v `runs/live/bot.jsonl`.
3. **Klíč patří jednomu vláknu.** Restart bota dělá jen vlákno, které má klíč a oprávnění.
4. **Hot-reload strategie.** Změna `bot/strategy.py` se projeví v dalším kole. Rozbitý soubor = prázdná kniha (0 PnL).
   → Nové verze psát do `strategy_v2.py` apod. a přepnout až po gate.

## Backtest a čísla

5. **`bot/backtest.py` nemodeluje self-impact** (fill za historickou DA, realised beze změny). Čísla v0 při 60 a 180 MW jsou
   přehnaná; platná jsou jen při 20 MW a i tam mírně optimistická.
6. **v0 +412 vs +364 EUR/den** pochází ze dvou různých backtestů. Obojí je in-sample ve volbě pravidla (lookback 60 d, |t| ≥ 3).
   Brát jako řád.
7. **Historie je zero-team.** Živé ceny obsahují ostatní týmy; impact i edge z historie jsou horní odhad edge a dolní odhad nákladů.
   Sledovat live PnL proti replay.

## Strategie

8. **Self-impact na realised:** náš nedodaný objem je systémová nerovnováha, ~0,0195 €/MWh na MW proti nám; s DA impactem ~0,0086
   celkem ~0,028. Při 180 MW ~5 €/MWh, víc než průměrný hodinový edge. → v0 s plným limitem od 04:00 prodělává; optimum ≈ 17,6·|edge| MW.
9. **Cap/floor ceny (price taker).** Při herdingu (1 000 MW na stejné straně) taker −13,7M vs limit +1,0M (180 MW, 2 roky).
   → Od 00:00 používat `limit_price(DA_hat, ŝ)` z `bot/impact.py`.
10. **Chyba předpovědí je ex ante skoro nepředvídatelná** (OOS R² 0,00–0,04). Edge je v systematických biasech (wind +549 MW,
    termika −727 MW, tvar load F4, revize běhů), ne ve výběru providera.
11. **Časové zóny.** `market_tz` je UTC, bot loguje lokální hodiny, hodinové biasy v poznámkách jsou v UTC. Nemíchat.

## Dokumentace

12. **Analytické skripty v `/tmp`** zmizí s restartem. Archivované jsou v `research/scripts/`, ale mezivýsledky (`*.parquet`) ne.
13. **note-mcp `save_note` přepisuje celou poznámku.** Těsně před zápisem znovu přečíst a měnit jen vlastní sekci.
