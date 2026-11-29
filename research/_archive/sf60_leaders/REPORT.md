# SF60 leaders na úrovni hodin/orderů: aLLMonds, gex, Gaians, Els @60 MW (29. 11. ~00:50 CET)

Read-only, GET-only. Nic nenasazeno, `bot/` beze změny. Vstupy (mimo git): `data/orders_decode/batch.json` (dekódované q_h z DA křivek, 1a),
`research/leaders60/data/` (teams_all + teamday, dashboard). Herní dny 07-31..08-31, 32 settled 60MW dní.

```
nice -n 19 uv run python -I research/sf60_leaders/hourly.py      # per-leader per-day q_h, beta, flipy, hodinový profil -> out_hourly.txt
nice -n 19 uv run python -I research/sf60_leaders/disagree.py    # dny, kdy lídři stáli jinde než my -> out_disagree.txt
nice -n 19 uv run python -I research/sf60_leaders/live_rule.py   # live paired test pravidla lagdis -> out_live_rule.txt
nice -n 19 uv run python -I research/sf60_leaders/bt_lagdis.py --out research/sf60_leaders/out/bt   # 550 d gate engine @60
```

## Co dělá každý lídr (dekódováno z křivek; pokrytí 60MW dní: gex 26/32, aLLMonds 21, Gaians 12, Els 0)
- **aLLMonds** (+422k): celodenní strana, 60 MW všech 24 h na 14/21 dekódovaných dní (bitově = ±full_buy), market (buy za 1200, sell limit ~DA−8).
  Strana souhlasí se znaménkem našeho denního netu 81 %, s lag-1 dopolednem (am1) 78 %. Žádné hodinové otáčení kromě smíšených dní.
- **gex** (+419k): stejná kostra, víc částečných dní (4–7 flat hodin, 3–11 flipů), plošný long tilt ~+0,3 cap ve všech hodinách. Souhlas s naším netem 84 %, am1 68 %.
- **Gaians** (+379k): **hodinový profil = dashboardový hourly bias** (long 08–14 UTC +0,7..0,8 cap, short 19–20 UTC −0,2) na smíšených dnech, jinak plná strana. Souhlas s am1 0,91, s námi 0,78.
- **Els** (+362k): při 60 MW ani jeden den nedekódovatelný (žebříky/částečné velikosti, ~2,7× škálování z 20 MW). Z denního PnL: beta jako ostatní lídři, nižší amplituda.

## Flip short → long
Klouzavá 10denní beta na full-buy (publikované PnL): všichni 4 lídři i **my** jsme byli 07-04..07-14 na −0,4..−0,9 a 08-08 na +0,46..+0,61 (my +0,48).
**Lídři se nepřeklopili rychleji než my.** Beta 08-13..08-23: lídři +0,25..+0,75, my +0,40..+0,51. Rozdíl nedělá režim, ale jednotlivé dny.

## Kde vzniká mezera (průměr 4 lídrů − my = 286k)
- 16/32 dní mají lídři jinou čistou stranu než my: mezera tam je 109k, z toho **08-24 sám 112k** (my −73k, sell do solar-error dne).
- Zbylých ~177k připadá na dny se stejnou stranou: lídři mají lepší hodinový výběr nebo menší magnitudu ve špatných hodinách. To je kvalita Ŝ, ne pravidlo.
- **Žádná veřejná gate feature nepředpovídá jejich stranu v dnech nesouhlasu:** am1 0,44, D−2 0,38, EWMA7 level 0,44, ΔDA(D−1 vs D−2) 0,31. Je to na úrovni mince nebo hůř.

## Nejlepší replikovatelný kandidát: `lagdis` (v dnech, kdy sign(ΣŜ) ≠ sign(am1), q × f; to je jediné, co dekódování naznačilo)
| test | f=0 Δ (t) | ex-top-5 Δ (t) |
|---|---|---|
| live 60 MW (32 d, frictionless, náš log) | +100k (+0,62) | −45k (−0,50) |
| live 20 MW (210 d) | −308k (**−3,54**) | −159k (−2,78) |
| live 20 MW Apr–Jul | −156k (−3,20) | −68k (−2,29) |
| historie 550 d @60 (gate engine, base 7 889 550 = parita s leaders60) | **−1,80M (−4,88)** | −1,42M (−4,29) |
f=0,5 je polovina (lineárně). **KILL.** V dnech nesouhlasu s lag-1 má náš Ŝ dlouhodobě pravdu. Live +100k při 60 MW stojí na 4–5 dnech (08-24, 08-26, 08-19, 08-10).
Ostatní kandidáty (hbs bias jako Gaians, lvl/drift, agst) už zabila research/leaders60 (|t| < 1,5 na historii, @180 nula).

## Verdikt
Replikovatelné pravidlo: **NE**. Lídři hrají fundament + market celodenní stranu. Strana jim s námi souhlasí v 75–84 %, liší se v pár trendových dnech bez gate-legálního prediktoru.
Deployable diff: žádný (t na historii záporné). Páka zůstává kvalita Ŝ v letních wind/solar error dnech (D1 / live60_diag).
