# Audit 1dc4ceb (`RHAT_UNIFIED_ALPHA = 0.55`): kdo měl pravdu

Read-only audit. Žádný zásah do `bot/`, live ani 1dc4ceb. Data refreshnutá 2026-11-29 04:24 UTC (`research/fresh_data/refresh.sh`):
křivky `data/orders_decode/curves ∪ data/sf_shadow/curves` do **2027-07-30**, settlement do 2027-08-01.

## TL;DR

- **Matyášovo číslo je skutečné a reprodukovatelné.** Jeho metodikou (všechny dny re-clearované s capem 180 MW) vychází
  UNI.55 − 8f4436b **+2.8k/den, t 2.29** na 720 dnech (do 04-04: +3.1k, t 2.53). On uváděl +2.47k, t 1.99. Chyba v jeho kódu
  ani v našem nenalezena.
- **Rozpor s našimi re-cleary dělá jediná volba: cap na dnech před R3.** Při 180 MW capu je R2 **kladné**
  (R2a +2.1k t 1.28, R2b +3.2k t 1.72), při skutečném 60 MW capu **záporné** (R2a −2.8k t −1.96, R2b −2.8k t −1.75).
  Obě vlákna tedy měřila správně, jen něco jiného. Matyášovo R2 je kontrafaktuál „180 MW book do 60 MW davu“.
- **V jediném režimu, který odpovídá live (R3, 180 MW), je přínos malý a OOS mizí:**
  R3 celé (250 d) +3.0k t 1.15. Do 04-04 +4.8k t 1.38. **04-05..07-30 +1.0k t 0.25, ex-top-5 −3.6k.**
  Jeho vlastní R3 okno (do 06-12) reprodukuji téměř přesně (Δ +3.3k vs jeho +3.06k). Skutečně post-commit dny
  06-13..07-30 (48 d): **+1.9k t 0.30, ex5 −7.8k**. Live dny 1dc4ceb (07-01..07-30, n 30): **+0.1k t 0.02**.
- **Riziko je u UNI.55 vyšší:** max DD na R3 do 04-04 −270k vs −135k, v OOS −300k vs −240k, OOS Sharpe 2.8 vs 3.8, nejhorší den −230k vs −99k.
- **Verdikt: Tier A FAIL, Tier B FAIL (z 1.15), ale ani škoda není prokázaná (OOS Δ ≈ 0).** Doporučení (rozhoduje uživatel):
  **ROLLBACK na 0.0 je obhajitelný z důvodu rizika, ne kvůli ztrátě.** KEEP nemá oporu v datech. TWEAK alpha 1.0 nesplňuje Tier A (viz níže).

## 1. Validace (obě strany)

| kontrola | výsledek |
|---|---|
| re-clear našich skutečných objednávek vs reálné PnL, 720 dní | corr **1.0000**, průměr +2,360 vs +2,358 |
| totéž jen na live dnech 1dc4ceb (07-01..07-30) | corr 1.0000, +9,913 vs +9,926 |
| náš vzorec q_live (0.025·S/0.039 + 2·sh + 80·z·w, noc 40·z) vs logovaný book 8f4436b (06-18..06-30) | corr **0.9999**, mean abs diff 0.38 MW |
| naše simulace UNI.55 vs skutečný live ladder rhatu0.55 (07-01..) | buy/sell MW corr 1.0000, nejvyšší buy cena corr 0.983 (průměr −0.8 €), re-cleared q corr 0.957 |

Simulace tedy věrně kopíruje jak baseline, tak kandidáta. Zbytková odchylka UNI.55 (q corr 0.957) jde z R̂ (bias cache,
installed MW na posledních dnech dopočtené ffill); denní Δ sim − live je −375 €/den průměrně (sd 11k), bez systematického posunu.

**Nalezená drobnost v datech (ne v kódu):** `/tmp/sf_r3x/fresh/pnl_vm.jsonl` **nemá** dny 2025-11..2027-03, ačkoli
`FRESH_DATA.md` tvrdí „complete from 2025-01-01“. Kdo bere own-books jen z VM logu, tiše přijde o ~470 dní. Tady se slučuje
s lokálním `runs/live/pnl.jsonl`.

**Přímá reprodukce jeho R3 okna:** 202 dní = 2026-11-23..**2027-06-12**. Naším kódem vychází UNI.55 +16,199 vs 8f4436b
+12,897, Δ **+3,302**/den, ex5 +157. On uvádí +15,620 vs +12,562, Δ +3,058, ex5 +4. Shoda je v rámci rozdílu v R̂ cache.
Jeho vzorek tedy už obsahoval 04-05..06-12. **Skutečně post-commit OOS je jen 06-13..07-30 (48 d): UNI.55 +1.9k, t 0.30,
ex5 −7.8k** (UNI.75 +5.9k t 0.95, UNI1.0 +9.0k t 1.34). Na 04-05..06-12 (69 d) je UNI.55 +0.3k (t 0.07).

## 2. Zdroj rozdílu

| faktor | vliv |
|---|---|
| **cap 180 vs 60 na dnech před R3** | **rozhodující**: mění znaménko R2 (−2.8k → +2.1k/+3.2k na den) |
| baseline | obě strany 8f4436b book (jump 80/40, shape14x2). Náš q_live ověřen proti live logu (corr 0.9999). Vliv 0. |
| období | jeho 654 d (R3 do 06-12) vs naše dřívější 496 d (do 04-04). Na 672 dnech do 06-12 vychází jeho metodikou +2.86k, t 2.33. Na rozdíl to nemá vliv. |
| k dopadu | k 0.0087/0.02/0.028 mění Δ o ±0.5k, znaménko nikde |
| holiday load | součástí live S (base z logovaného s_post), q_live sedí na logovaný book. Vliv 0. |
| metrika | obě strany PnL `q·(R − k·(q − q_own) − cp)`, own orders stripnuté. Score jsme nepoužili. |
| bug | žádný nalezen na žádné straně (validace v §1). Jediná vada: neúplný VM pnl log (výše). |

**Ostatní vlákna:**
- „Round 2 Strategy Performance Drop“ (ztráta na 60 MW 2026, 180 MW t 1.6): **sedí**, odpovídá capu 60 a R3 t 1.15–1.6.
- „Round 3 Competitor Strategy Reset“ (opačné znaménko v R2): **sedí**, je to jen jiný cap.
- Monitor „MM J60 +12k/den vs book na 84 dnech R3“: **baseline artefakt.** Porovnával se proti tehdy logovanému booku
  (na R3 do 04-04 re-clear našeho skutečného booku **−0.1k/den**), ne proti 8f4436b (+17.1k/den). Čisté MM (MM0)
  proti 8f4436b ztrácí −11.6k/den (t −2.27).

## 3. Rozhodující test na čerstvých datech (k 0.02, Δ/den UNI − 8f4436b, skutečné capy)

| okno | n | UNI.35 | **UNI.55** | UNI.75 | UNI1.0 | MM0 |
|---|---:|---:|---:|---:|---:|---:|
| R2a (60 MW) | 238 | −3.7k (−2.31) | **−2.8k (−1.96)** | −1.8k (−1.53) | −0.7k (−0.81) | −4.6k (−2.55) |
| R2b (60 MW) | 232 | −3.6k (−2.07) | **−2.8k (−1.75)** | −1.8k (−1.27) | −0.8k (−0.69) | −4.8k (−2.48) |
| R3 ..04-04 | 133 | −0.4k (−0.12) | **+4.8k (+1.38)** | +7.6k (+2.01) | +10.3k (+2.49) | −11.6k (−2.27) |
| **R3 04-05..07-30 (OOS vůči ladění baseline)** | 117 | −0.4k (−0.09) | **+1.0k (+0.25)**, ex5 −3.6k | +3.0k (+0.74) | +3.8k (+0.89), ex5 −1.3k | −4.1k (−0.87) |
| z toho live 1dc4ceb 07-01.. | 30 | −3.4k | **+0.1k (+0.02)** | +4.4k (+0.60) | +6.4k (+0.76) | −9.7k |
| R3 celé | 250 | −0.4k (−0.15) | **+3.0k (+1.15)**, ex5 +0.4k | +5.4k (+1.98) | +7.3k (+2.44) | −8.1k (−2.31) |

Hodinové bloky UNI.55 (Δ/den): do 04-04 `00-05 +307, 06-11 +3277, 12-17 +1585, 18-23 −330`; OOS `−377, +367, +669, +328`.
Ranní výhoda z R3a v OOS skoro zmizela. Měsíčně (R3): XII +10.3k, I +10.4k, II +5.0k, III +2.2k, IV −3.2k, V +4.3k, VI +1.2k, VII +0.1k.
Klesající trend. Top/worst dny ±80–160k (2026-12-11 +156k, 2027-04-15 −161k). Δ je těžkoocasé, a proto je ex5 v OOS záporné.

**Pozor na in-sample baseline:** jump 80/40 v 8f4436b byl laděn na R3 ≤ 2027-03-31 (`research/opp180_jump`). R3a je tedy
in-sample pro obě strany. Čisté je až 04-05+, kde je Δ ≈ 0.

## 4. Verdikt

- **Tier A** (550+ d paired t ≥ 2, live ne horší, ex5 > 0):
  - skutečné capy: 720 d t −0.66. **FAIL.**
  - Matyášova metodika (cap 180 všude): 720 d t 2.29, ex5 +1.8k. Historie by prošla, jenže live/OOS je jen +0.1k (t 0.02) a
    OOS ex5 je záporné. **FAIL**, i když nejde o „horší“, ale o „žádný přínos“.
- **Tier B** (stejné znaménko, z = (t_hist + t_live)/√2 ≥ 2): R3a t 1.38 + OOS t 0.25 → z 1.15. **FAIL.** Navíc nejde o malou úpravu.
- **Výsledek: KEEP nemá oporu, škoda není prokázaná.** Doporučuji **ROLLBACK (alpha 0.0)**, protože UNI.55 v live režimu
  nepřidává PnL a zdvojnásobuje drawdown. Je to volba podle rizika, ne podle prokázané ztráty, a rozhoduje uživatel.
- **TWEAK:** mřížka {0.35, 0.55, 0.75, 1.0} je převzatá z 49c80a2, commitnutého před staženými OOS křivkami, takže je
  pre-registrovaná. Alpha 1.0: R3 t 2.44, cap-180 historie t 4.1, ale OOS t 0.89 (ex5 −1.3k), OOS max DD −490k vs −240k.
  Monotónní růst s alpha naznačuje, že výhoda jde z velikosti/rizika, ne z MM. Tier A nesplňuje. **Nenasazovat bez dalšího OOS.**

## Kdo měl pravdu

- **Matyáš:** jeho čísla jsou poctivá a reprodukovatelná, bug ani look-ahead nenalezeny. Přecenil ale jejich váhu: 2/3
  jeho vzorku (R2) je kontrafaktuál s capem 180 na 60 MW křivkách, a R3 ex5 +4 (jeho vlastní číslo) už tehdy ukazovalo,
  že na 180 MW nic robustního není. Nová OOS data to potvrzují (Δ ≈ 0).
- **Naše vlákna:** měřila správně (skutečné capy), ale sdělovala to jako „Matyáš se mýlí“, aniž by našla příčinu (cap).
  Monitor „+12k“ byl artefakt baseline.
- **Shodně platí:** na live režimu 180 MW nedává 0.55 proti 8f4436b měřitelný rozdíl v PnL, ale přidává riziko.

## Soubory

- `prep_base.py`: kopie `/tmp/sf_r3x/fresh/h/prep.py`, base postavená do `/tmp/audit055/h/` (sdílený base se nepřepisuje).
- `fresh_h2h.py`: re-clear 720 dní (own-books lokální + VM log), varianty při skutečném capu i cap 180.
- `analyze_fresh.py` → `results_fresh.txt`, `extra.py` → `results_extra.txt` (Matyášova agregace, DD, Sharpe).
- Spouštění: `cd /tmp/audit055/h && python prep_base.py`, pak `.venv/bin/python -I research/audit_rhatu055/fresh_h2h.py`
  a `analyze_fresh.py` (cesty do `/tmp/audit055`).
