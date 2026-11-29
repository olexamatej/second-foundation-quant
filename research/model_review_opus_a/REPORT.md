# Nezávislá revize modelů live bota (opus_a)

Revidovaný commit: **86645c3** (`git pull --rebase` = up to date). Během psaní master postoupil na 499ea0f, ale `git diff 86645c3 499ea0f -- bot/` je prázdný, takže závěry platí i pro HEAD. Vše read-only. Nevolal jsem herní API ani VM, nesahal jsem do bot/ ani runs/live a nic jsem necommitoval. Skript a výstup: `check_dead_flags.py`, `out_dead_flags.txt`.

## 1. Verdikt

Gate legalita je v pořádku. Ve všech vrstvách jsem nenašel lookahead:
- D-1 00–11 se používá jen přes `t ≤ gate−1h`,
- lagy jsou ≥2 dny,
- shape bere okno [D−15, D−1).

Matematika sizingu (q* = S/2K, přepočet tiltu Ŝ += MW·2K/β) je správně.

Hlavní problém je architektonický: **live kniha je ve skutečnosti jen unified MM.** Objem je vždy plný cap ±180 MW na stranu v 10 konvexních tranších 8–44 EUR, nezávisle na q. Celý v1→v2→v2r→v2rd→v2rb řetězec se do ceny propisuje jen přes střed `r_adj = r_hat + 0.6·q + extra`. Z toho plyne:

- **Ŝ_v2 je v centru dvakrát.** Má váhu 0.5 přes v2_raw a ≈0.385 přes α·q, celkem ≈0.885, přitom na R3 corr(Ŝ, spread) = −0.02.
- **Wind jump je v centru 2.5–3× víc, než kolik je fyzikální sklon.** V hodinách 0–11 je to 48–49 EUR/z proti změřeným 15–19 EUR/z.
- **Čtyři knoby citované jako live edge jsou pod unified mrtvé:** HB14, H13/WEAK_S, sobotní weak-buy a aggressive OFF. Ověřeno, změna 0.000 EUR / 0.000 MW. Ožívají jen ve fallbacku.
- **Fallback po restartu je tichý.** Unified potřebuje ≥72 spárovaných hodin, a když je nemá, vrátí `None` bez logu. Bot pak několik kol obchoduje jinou strategii (jednostranný v2rs book, 136 orderů).

Empirie unified je slabá:
- ~11 parametrů laděných na stejných 710 dnech,
- čistý OOS 08-08..09-01: t 0.18, bez 5 nejlepších dnů −12.9k,
- NEW ≈ U55 × 1.48 v průměru i sd, tedy stejný Sharpe při vyšší páce (max DD −411k vs −300k).

Doporučení: nic nevypínat (memory „find fixes, not kills“). Opravit tichý fallback a přeškálovat jump, obojí ověřit párově (testy níže). Live změna jen se souhlasem uživatele.

## 2. Vrstvy

| Vrstva | Účel / ekonomický důvod | Důkaz | Problémy |
|---|---|---|---|
| v1 ridge (`_v1_core`) | spread z marginu, tightness a odchylek providerů, recent h14/h60/d7 (shift 2) | slabý (historie 2023-24, nulový crowd) | `fillna(0)` maskuje chybějící feature. Pod unified se ven dostane jen přes Ŝ→q→α |
| v2 strukturální imbalance + DA váhy (`_v2_core`, `features.DA_WEIGHTS`) | imbalance per tech × c, DA ridge → D̂, Ŝ | slabý: R3 corr(Ŝ, spread) −0.02 | Ŝ je dvakrát v centru (0.5 v2_raw + 0.385 α·q ≈ 0.885). DA váhy providerů (0.664/0.212/…) jsou fit na historii a na R3 nejsou re-check |
| v2r lag-1 | γ·mean(D-1 00–11) | slabý | legální. v2_raw v unified lag-1 **nemá**, ale seed `_seed_from_v2_caches` (strategy_rhat_mm.py:195) bere v2rb Ŝ **s** lag-1, tedy jiná definice (soubor ji přepíše) |
| v2rd D̂ bias + HB14 | per-hour bias 14 d | HB14 60 MW t 3.9, historie t 0.28 | **pod unified mrtvé** (ověřeno 0.000/0.000). Ve fallbacku hýbe jen cenou o 9–16 EUR |
| v2rb drift / solar | EWMA denních reziduí ≤ D−2, K 0.5, cap 15 | žádný samostatný (solar corr −0.002, off) | drift se propisuje jen přes q·α. SOLAR je mrtvý kód |
| thermal_merit NUC | vracející se jaderné výpadky (GW × walk-forward sklon) | slabý | v2_raw v unified ho nemá, dostane se ven jen přes α·q (×0.385) |
| shape14 ×2 MW/EUR | 14d hodinový profil spreadu | R3 +3.35k (t 3.3), R2 ~0 | v centru 1.2 EUR na 1 EUR shape. Překryv s per-hour EWMA biasem b_v2/b_arch, takže hodinový vzor je počítán 2–3× (shape + EWMA + HB14 ve fallbacku). Po restartu „off“ |
| půlnoční wind jump z | f(D,00) − f(D−1,23) vs DA výskok | LOO +2.7k (t 2.18), OOS stabilní | **přepočet**: book 40/80 MW·0.6 + extra 25/12 = 49/48/24/12 EUR/z (h 0–5/6–11/12–17/18–23) proti fyzikálnímu sklonu 14.7–18.6 EUR/z (corr ~0.2). Dvě vintage předpovědí (23:00 z briefu D−2), takže z měří částečně revizi. Po restartu „off“ (chybí řádek ve wind_h23.json) |
| holiday shift | −334.5 MW load → −7.51 EUR Ŝ | žádný (operátorský override 60 MW PnL gate) | pod unified jen q −4.8 MW, tj. ≈ −2.9 EUR (zředěno ~0.39×). v2_raw ho nemá. Seznam má 5 dní, chybí 24.–26.12, 1.1, 8.5, 5.–6.7, 28.9, 28.10 |
| beta sizing q = β·Ŝ/2K | shrink Ŝ ~40× | slabý: 0.025 vs 0.05 +0.7k/den, t 0.4 | při 8 EUR edge je q* = 205 MW > cap, takže skutečné omezení je chyba předpovědi, ne impact. Latentní: `rs.OFF == 0` → base_ladder bez β, tedy q 40× (strategy.py:229) |
| R_hat arch ridge + EWMA bias + load jump | nezávislý fyzikální odhad R. Bias per hour HL 5 d, prior 2, min 72 h. Load f2 jump −6 EUR/z | EWMA bias ~0 (LOO), load jump +1.1k stabilní | arch je fitovaný jednou na 2023-24 (λ 150), b_arch v live −35..−47 EUR (prosinec 2027), tedy velký drift. Per-hour efektivní vzorek 5–7 dní (SE ~10–15 EUR). Load jump bere jediný provider (data-mined) |
| unified MM R_hat + α·q | převod chtěných MW na cenový posun středu | h2h3: 180 MW +5.9k (t 1.62), 60 MW −3.5k/den (t −2.33). OOS α −1.0k. „Navrženo off, neschváleno“ | α=0.6 EUR/MWh na MW: jednotky sedí (0.6·q = 0.385·Ŝ_book). Objem nikdy nezávisí na q. Tiché `return None` (strategy_rhat_mm.py:573, 594) |
| ladder 8–44 convex | 10 tranší/stranu, váhy (0.2+u)^1.5, plný cap každá strana | ladder LOO +3.2k, ale OOS −2.1k | vždy 480 orderů a net=0 v logu. Expozice je řízena jen polohou středu vůči DA |

## 3. Top 5 rizik / bugů

1. **Wind jump přepočítaný 2.5–3× v centru.** Book tilt `tilt_mw`/night `s_hat` (bot/strategy.py:432, :443) se přes α·q dostane do středu a k tomu `extra` (bot/strategy_rhat_mm.py:617–621). V hodinách 0–11 je to 48–49 EUR/z vs změřených 15–19 EUR/z. Při |z| > ~1.5 je kniha prakticky jednostranná na plných 180 MW. Průměrný LOO zisk (+2.7k, t 2.18) tail riziko neměří.
2. **Tichý fallback po restartu nebo mezeře v cache.** `_causal_r_bias` vyžaduje ≥72 spárovaných hodin (bot/strategy_rhat_mm.py:325, :347) a `decide_unified` pak vrátí `None` bez logu (:573, :594). bot/strategy.py:501 tiše padne na jednostranný v2rs book (11-06: 136 orderů, bez řádku rhat-unified).

   Zdroje mezer:
   - round data jen 3 dny,
   - pnl.jsonl o 20 dní pozadu (run.py merge_pnl_log),
   - mezera v rhat_mm_raw.jsonl 10-16..11-06; soubor má mode 0640 vs 0664 u sourozenců, tedy nejspíš externě nahrazen.

   Moje rekonstrukce spárovaných hodin sedí s logem přesně: proces 1 11-05 = 60 h → fallback, 11-06 = 84 → unified; proces 2 fallback 11-06..11-09, unified od 11-10. Ze stejné příčiny jsou „hour shape: off“ (strategy.py:255, potřebuje ≥7 dní) a „wind jump: off“ (strategy.py:296, chybí D−1 23:00).
3. **Mrtvé knoby pod unified.** HB14 (strategy.py:34–37, v2rd HOUR_DAYS), H13/WEAK_S (v2rs), sobotní weak-buy (strategy.py:134) a aggressive OFF mají pod unified změnu 0.000 EUR / 0.000 MW (6 dní, 10-14..10-19-2024, včetně soboty). Ve fallbacku hýbou jen cenou (9–20 EUR), objemem nikdy. Atribuce PnL a rollbacky přes tyto knoby jsou proto pod unified bez efektu. SIZE_BETA je naopak pod unified živý (cena ±8–21 EUR).
4. **Pákový / přeučený unified střed** (strategy.py:120, strategy_rhat_mm.py:55–70, :624).
   - ~11 parametrů na stejných dnech, `exp_beat_els.py` necommitnutý, čistý OOS t 0.18 (ex5 −12.9k).
   - sd ×1.48 při stejném Sharpe, max DD −411k, nejhorší den −269k.
   - Objem je vždy ±180, takže jedinou pojistkou je poloha středu.
   - Ŝ_v2 má váhu ≈0.885 při corr −0.02 na R3. Holiday je zředěný na 0.39×.
5. **Hodinový vzor počítaný vícekrát a drift arch modelu.**
   - Per-hour EWMA bias (strategy_rhat_mm.py:362, efektivně 5–7 dní na hodinu) + shape14 (strategy.py:245) + HB14 ve fallbacku.
   - b_arch −35..−47 EUR ukazuje, že arch ridge z 2023-24 (λ 150) je mimo režim.
   - Seed v2_raw má jinou definici než live (strategy_rhat_mm.py:195–203).
   - `data/market_index/live.sqlite3` lokálně neexistuje, takže `_seed_arch_from_sqlite` (:206) a sqlite fallback load_f2 jsou mrtvé.
   - Latentní bug: β-bypass při `OFF == 0` (strategy.py:229) dá q 40×.

## 4. Top 3 levné testy

1. **Přeškálování jumpu (párově R3 + OOS 08-08+).** Re-clear unified knihy s celkovým posunem středu omezeným na ~17 EUR/z, tedy `SF_RHAT_EXTRA_NIGHT_W=0`, `SF_RHAT_EXTRA_EVE_W=0` a odečíst jump z q_target před α. Varianty mezi tím (0.5×, 0.75×). Metriky: mean, t, nejhorší den a PnL v dnech s |z| > 1.5. K tomu regrese R − DA na z jen pro full-cap dny.
2. **Restart replay.** Simulovat `decide` se spreads omezenými na 3 dny + pnl.jsonl o 20 dní pozadu a s prázdnou nebo děravou rhat_mm_raw.jsonl. Spočítat kola ve fallbacku a jejich PnL vs unified. Kandidáti na opravu, ověřit v replay:
   - při warm-upu dopočítat v2_raw/arch_raw pro minulé dny z history,
   - nahradit per-hour bias globálním, když je hodin < 72,
   - logovat důvod `None`.
3. **Ablace složek středu na OOS 08-08+.** Postupně vynulovat: α·Ŝ část q, shape, jump, b_v2/b_arch (per-hour → global) a v2_raw váhu 0.5 → 0. Pro každou složku corr(složka, R − DA) a párové ΔPnL. Cílem je zjistit, zda Ŝ_v2 v centru (≈0.885) něco nese, nebo jen přidává varianci.
