# H3 — nesouhlas znaménka lag-1 overlay vs Ŝ_v2 → shrink / 0× / drop overlay

**Verdikt: NO-GO.** Pro kolo 04:00 CET 180 MW nic neměnit.

## Setup
- Baseline = `a_live` z march_flip (Ŝ_v2r + live EWMA shift k=0.5/hl=10/cap=15, plain D̂ ladder, 10 orderů).
  Každá varianta ve dvou knihách: `rb` = v2.ladder (v2rb_no_dhat) a `rs` = v2rs split ladder (OFF=20, FRAC=0.5).
- Nesouhlas: **h** = per hodina `sign(Ŝ_v2,h) ≠ sign(overlay)`; **d** = per den `sign(mean Ŝ_v2) ≠ sign(mean overlay)`.
- Varianty: `*_half` = q×0.5, `*_zero` = neobchodovat, `*_drop` = Ŝ = Ŝ_v2 + shift (bez overlay) v označených hodinách/dnech.
- Historie: engine march_flip/hist.py (DA-curve clearing, 2023-07-01…2025-01-01, 550 dní). Live: engine march_flip/live.py,
  **59 replayovatelných dní** (01-05…04-07; mezitím přibyly dny, proto ne 49). MAM = 2024-03…05.
- Kód: `h3var.py` (logika), `hist.py`, `live.py`, `analyze.py`; plný výstup `out/analyze.txt`.

## Výsledky (Δ vs baseline, k EUR, paired denní t)

| varianta | hist rs 60 | hist rs 180 | MAM rs 180 | live rs 180 all | live rs 180 Jan–Feb | live rs 180 Mar+ |
|---|---|---|---|---|---|---|
| h_half | −722 (t −3.1) | −893 (−1.4) | −262 (−0.8) | −203 (−0.9) | −21 (−0.1) | −181 (−1.2) |
| h_zero | −1651 (−3.5) | −3206 (−2.5) | −750 (−1.2) | −539 (−1.2) | −132 (−0.4) | −406 (−1.3) |
| h_drop | −153 (−0.7) | −651 (−1.2) | +17 (+0.1) | −391 (−1.4) | −230 (−1.2) | −161 (−0.8) |
| d_half | −1238 (−5.4) | −2135 (−3.4) | −335 (−1.1) | −354 (−1.7) | −168 (−1.0) | −186 (−1.4) |
| d_zero | −2684 (−5.8) | −5816 (−4.5) | −870 (−1.4) | −829 (−1.9) | −412 (−1.2) | −417 (−1.5) |
| d_drop | −465 (−2.1) | −1392 (−2.4) | −263 (−1.1) | −16 (−0.1) | −72 (−0.4) | +57 (+0.6) |

Kniha `rb` (v2rb_no_dhat) dává stejný obraz (hist 180: h_half −1003 t −1.7, d_drop −1174 t −2.5; live 180 d_drop −40 t −0.2).
**Ani jedna z 24 kombinací (varianta × kniha × MW) není kladná na historii.** Worst day se u shrinků zlepší jen marginálně
(live rs 180: −282k → −241k u h_half/h_zero), u day-variant vůbec (nejhorší dny nejsou označené).

## 8 špatných dní
- V replay je jich jen 5 (01-25, 01-28, 02-11, 03-15, 03-16); 02-28, 03-05, 03-26 nejsou replayovatelné (chybí Ŝ/D̂ ve storech).
- Denní flag chytí **2/5** (01-28, 02-11). Nejdražší 03-16 a 03-15 (a mimo seznam 03-19, 01-25) mají overlay i Ŝ_v2
  **ve stejném směru** — oba špatně, takže nesouhlas na nich nic neříká. Podíl hodinových flagů: 0.42 špatné dny vs 0.39 ostatní → žádná diskriminace.
- Úspory vs ztráty jinde (live rs 180, replay base na 5 špatných dnech −761k):
  - h_half: +140k na špatných / −343k na ostatních; h_zero: +281k / −819k
  - d_half: +63k / −417k; d_zero: +127k / −956k
  - d_drop: −100k / +84k (na špatných dnech dokonce horší); h_drop: −21k / −370k
- Zrcadlo (souhlas → plná velikost) nic nepřidává: když se shodnou, je q typicky už na capu; problémové dny jsou právě
  „shoda a obě špatně“, tedy na straně, kterou H3 nemůže ošetřit.

## Proč to nefunguje
Nesouhlas overlay vs Ŝ_v2 se vyskytuje v ~43 % dní (a ~85–90 % dní má aspoň jednu nesouhlasnou hodinu) a v těchto
dnech má součet Ŝ stále pozitivní edge — shrink tedy hlavně ořezává dobré dny. Regime flipy (březen) se projevují
tak, že lag-1 *i* struktura táhnou stejně špatně, nikoli tím, že by se rozcházely.

## Verdikt
**NO-GO** pro 04:00 CET 180 MW. Kritérium „ne horší na historii A na live Jan–Feb, zisk nad šum“ nesplní nic:
všechny varianty jsou na historii záporné (t −0.7 až −5.8), na live Jan–Feb také záporné. Jediný kandidát blízko nuly
na live (d_drop, +57k v březnu, t 0.6) je na historii −1.4M (t −2.4). Žádná změna funkce/parametru.
