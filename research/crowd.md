# Crowd: tok ostatních týmů a korekce Ŝ (mezivýsledek ~21:10 CET, live dny 2025-01-01..18)

Read-only. Vstup je GET cache vlákna live self-impact (`research/scripts/live_impact/cache/live_hours.csv`, `data_*.json`).
Kód: `bot/_v3_crowd.py` (čisté funkce), `research/scripts/crowd/predictability.py`, `research/scripts/crowd/replay.py`.

## 1. Tok ostatních
`others = team_net − own_net`. `team_net` = vyplněné limitní ordery týmů z živých křivek plus odhad nákupů za cap 1200 (teams.py). `own_net` = náš fill z own_results.
- 18 dní, 420 h. Průměr +37 MW, sd 80, kladný v 72 % hodin. Limitní část má průměr +4 MW a sd 59. Cap nákupy mají průměr +33 MW a sd 50. Šum odhadu cap složky je podle historie ~38 MW.
- Hodinový profil (UTC): 06–16 h +60 až +89 MW (nákup), 20–23 h −10 až −17 MW (prodej). Kopíruje historický hodinový bias spreadu, takže ostatní jsou naivní.

## 2. Předvídatelnost před gate (walk-forward OOS R² proti expanding průměru)
| prediktor | corr | OOS R² |
|---|---|---|
| expanding hodinový průměr ≤ D−2 | +0.37 | **+0.12** |
| historický hodinový průměr spreadu 2024 | +0.36 | +0.11 |
| stejná hodina D−2 | +0.33 | +0.06 |
| stejná hodina D−1 | −0.04 | −0.02 |
| spread stejné hodiny D−1 / D−2 | +0.06 / +0.04 | −0.02 / −0.01 |
| trailing 5d spread hodiny | −0.02 | −0.02 |
38 % rozptylu tvoří denní úroveň. Ta mezi koly nepersistuje (průměr dne D−1 má corr −0.34). Použitelná je jen hodinová složka.

## 3. Korekce a replay v2 (bez feeds, n=1) na 17 živých dnech
F̂ = shrunk hodinový průměr na MW limitu ≤ D−2 (`flow_profile`), corr(F̂, F) = +0.42. Ŝ_adj = Ŝ − 0.0195·s·F̂.
| škála (limit) | svět | v2 | v2+crowd | rozdíl/den | flipy strany |
|---|---|---|---|---|---|
| 1 (20 MW) | oba | 175.6k | 173.6k | −117 | 2 |
| 3 (60 MW) | týmy se počítají | 474.9k | 444.6k | −1.8k | 7 |
| 9 (180 MW) | týmy se počítají | 909.2k | 657.1k | −14.8k | 25 |
| 9 (180 MW) | jen naše pozice | 1.39M | 1.10M | −16.6k | 25 |
Při 20 MW je posun |K·F̂| = 0.56 EUR/MWh a order se mění o 0.15 MW/h, takže korekce je pod šumem.
Ztráta při 60/180 MW nevzniká logikou korekce. **Ŝ je na živých dnech posunuté o −21 EUR/MWh** (průměr Ŝ +12.2 proti skutečnému spreadu +33.1, corr 0.04), takže každý posun dolů stojí peníze. Po odečtení biasu se RMSE při 180 MW ve světě „týmy se počítají“ zlepší jen z 55.5 na 55.4 a ve světě „jen naše“ zhorší z 53.0 na 53.1.
Test hypotézy na 20 MW: sklon chyby Ŝ na −K·F̂ = −2.0, bootstrap 90 % [−21, +18] (ideál 1). Z dnešních dat to rozhodnout nejde.

## 4. Doporučení
**Nenasazovat teď. Počkat na 60MW kola a podle nich rozhodnout pro 04:00.** Nasadit (jako v3 env přepínač, ne do živých souborů) jen pokud platí obojí:
1. Vlákno live self-impact na 60MW kolech ukáže sklon residualu na `team_net` s 90% CI bez nuly a blízko −0.02.
2. Tok ostatních na MW limitu je ve 60MW kolech stabilní (teams škálují), tedy `others/limit` po hodinách ≈ profil z 20MW kol.
Jinak „není třeba“. Větší problém než crowd je bias Ŝ −21 EUR live (předat fanout:1 / v3).
Re-run: `.venv/bin/python research/scripts/crowd/predictability.py && .venv/bin/python research/scripts/crowd/replay.py` (replay zatím předpokládá limit 20 MW pro všechna kola, pro 60MW kola je potřeba doplnit `limit_mw` v `past`).

## 5. Dvojník (gex?): tok stejným směrem jako my (`research/scripts/crowd/twin.py`, `twin_lag.py`)
Naše strany jsou z runs/live/pnl.jsonl. Tok ostatních jsou kroky z orders_<day>.csv po odečtení našeho kroku (cena i MW sedí). Bereme v2 dny, rozdíly uvnitř stejné hodiny (oba toky sledují hodinový bias) a SE clusterované po dnech (G = 12).
| zdroj toku ostatních | naše strana D | D−1 | D−2 (kopie z vydaných křivek) | znaménko spreadu D−2 |
|---|---|---|---|---|
| limitní kroky bez termických artefaktů | **+17.3 ± 6.1 MW** | −3.3 ± 3.2 | +2.6 ± 2.7 | −5.5 ± 3.8 |
| jen kroky ≤ 20 MW (jednotlivé ordery) | +7.6 ± 4.4 | +0.4 ± 2.8 | +3.5 ± 2.4 | −3.9 ± 3.1 |
| + cap nákupy (odhad) | +11.5 ± 13.4 | −22.4 ± 6.9 | −3.2 ± 6.5 | +5.1 ± 6.5 |
- Existuje souběžný tok ~17 MW na naší straně (≈ jeden 20MW tým s koherencí ~85 %). Je **ve stejný den**, ordery jsou před gate skryté a kopie D−2 je nulová. Nekopíruje nás, má podobný fundamentální model. Velký anonymní tok to není.
- Pozor pro vlákno live self-impact: teams.py čte část termických kroků jako prodeje týmů (161 kroků > 20 MW, všechny sell, 72 uvnitř křivky za 85/87/106 EUR, ~126 MW, 24× za den). Naivní regrese pak dá falešných +41 MW „kopie D−2“. Kroky > 20 MW za cenu > −89.85 je potřeba vyřadit, ovlivňují i `team_net_lim`.
- Sizing při 180 MW, pokud dvojník škáluje a platí hypotéza o realised: −0.0195 · 0.87 · 180 ≈ **−3.0 EUR/MWh** proti nám, plus DA ~0.0087 · 155 ≈ 1.3 v průměru (medián 0). Funkce `bot/_v3_crowd.twin_adjust(Ŝ, limit)`. Protože q = min(180, |Ŝ|/0.039), mění to objem jen v hodinách s |Ŝ| < ~10 EUR a jinak jen limitní cenu o ~3 EUR.
