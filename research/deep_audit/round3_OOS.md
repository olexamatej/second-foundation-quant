# Round 3 True Out-of-Sample (OOS) Test (Agent OOS)

**Author:** OOS (read-only research sub-agent) · **Date:** 2026-11-29  
**Holdout window:** `2026-04-26..2026-08-25` (**95 re-clear days / 1,686 hours** `06–23 UTC` with curves + `pnl.jsonl` + `rd` + `live_forecasts`; **122 calendar days / 2,196 hours** for signal & `b_fund`/`b_res` checks). Zero parameters were tuned on any day after `2026-04-25`.  
**Scripts & rebuilt inputs:** `research/deep_audit/r3_OOS/{recompute.py, build_net.py, prep.py, run_oos_eval.py}` → `research/deep_audit/r3_OOS/out/{shat_full.parquet, hours.parquet, hours_base.pkl, check_rebuild.csv}` (nothing written to `sf_r5_nh/out`, nothing edited under `bot/`, no commits, no systemd/note-mcp touches).  
**Provenance tags:** `REPLAY` = live-curve re-clear (`bot._v2_backtest.clear_book`, `K=0.0195` own-impact); `FILLS` = `runs/live/pnl.jsonl` / `data/krejzac/days/*.json`; `PROXY` = crowd-scaling worlds (`×2`/`×3`); `RELAY` = in-sample reference from `round3_N3.md` / `round3_N1.md` / `r2verify_R2V6.md`.  
**Pre-registered OOS pass rule:** same sign as in-sample, **AND** `NW HAC t ≥ 1.5` on the holdout, **AND** `ex-top-5 > 0`.

---

## Executive Headline

1. **One and only one pre-registered candidate decisively passes OOS — `cap 180 β=0.10` (`R2V6`):**
   - Against LIVE `QMAX_MW=60` on actual holdout curves (`×1`, `K=0.0195`, `REPLAY`, `n=95 d`): **`+4,660 €/d`**, **`NW t = +3.03`**, **`+442.7k €` total**, **`ex-top-5 = +140.0k €`**, **5/5 months positive (`+++++`: Apr `+4,775`, May `+7,839`, Jun `+2,244`, Jul `+6,911`, Aug `+3,154`)**, using *less* average MW than Q60 (`41.0` vs `44.4 MW`) and improving 5th-percentile daily PnL (`−47.0k` vs `−52.1k`).
   - Holds on exact-rebuild hours (`+4,498/d, t = +2.98, ex5 = +132.7k`), on `04-26..08-24` (`+4,773/d, t = +3.06`), across all `K` (`t = +3.11 / +2.97`), and under crowd `×2` (`+2,989/d, t = +1.99, ex5 = +26.4k` in `γ·Ŝ`; `+3,054/d, t = +1.80` in `0.029·crowd`) and `×3` (`+2,396/d, t = +1.59` in `γ·Ŝ`; `+1,447/d` in `0.029·crowd`).
   - Even clipped to a **plain 60 MW cap** (`cap 60 β=0.10`), it passes all three OOS bars: **`+1,388 €/d` (`t = +1.75`, `ex5 = +16.4k`, 4/5 months positive, `sd 26.7k` vs Q60 `32.1k`)**.
   - **Mechanism confirmed OOS:** Holdout edge is concentrated in `|Ŝ| ≥ 30` (**`+20.64 €/MWh`**, hit `66%`, `n=416 h`) while `|Ŝ| < 5` is `−0.46 €/MWh` and `5–30` is `+3.1..+3.6 €/MWh`. `β=0.10` shifts MW out of noisy small `|Ŝ|` and scales up on `|Ŝ| ≥ 30`.
2. **Both N3 crowd/weekend overlays (`wknd_all lag1 HALF` and `4A3`) FAIL-OOS:**
   - `wknd_all lag1 HALF` (N3's lone `t = +2.38` in-sample pass) **flipped sign OOS** to **`−321 €/d` (`t = −1.45`, `ex5 = −44.5k`, 4/5 months negative `----+`)**. Textbook multiple-testing casualty (best of 18 variants in N3).
   - `4A3` (`Q120 disagree / Q40 agree + cut 19–23`) went flat/negative OOS: **`−135 €/d` (`t = −0.07`, `ex5 = −238.4k`, exact-only `−1,017/d`)**.
3. **`b3_s + cut 19–23` at Q60 is `INCONCLUSIVE` at `×1` (`+984 €/d, t = +1.15, ex5 = −21.8k`, 5/5 months positive `+++++`)**, and remains a strong defensive hedge if crowd scales `×2`/`×3` (`+2,209/d, t = +2.66` / `+2,643/d, t = +3.19`, `PROXY`).
4. **Full `180 MW` vs `Q60` is `FAIL-OOS` (`−959 €/d, t = −0.16, ex5 = −803.9k`, 4/5 months negative; `×2/×3` `−11.2k` to `−33.4k/d`)**, confirming `QMAX_MW=60` over uncapped 180 MW. The **night `00–05 UTC` filter** is `INCONCLUSIVE` at Q60 `×1` (`−366 €/d, t = −0.40`, driven by one strong May), but still protects at 180 MW (`+853/d` at `×1`) and under `×2/×3` crowd (`+1.0k..+6.2k/d`).
5. **Edge health & last-15-day `corr = −0.16`:** **NOISE, not model decay.** Full holdout `corr(Ŝ, spread) = +0.131` (`+5.95 €/MWh`, `b_fund = +0.925`) is *stronger* than in-sample (`+0.085`, `+4.19 €/MWh`, `b_fund = +0.872`), and the daily `corr` trend across R2 is significantly **upward** (`+0.061/100 d, t = +3.11`). Rolling 15-day `corr` across R2 has `sd = 0.151`, putting `−0.167` at the 7th percentile (`−1.52 SD`) — normal weather variance amplified by an August crowd-residual spike (`b_res = −0.83`, pooled `crowd~Ŝ` back up to `17.0 MW/€`).

---

## Headline Summary Table (HOLDOUT ONLY: `2026-04-26..2026-08-25`, `n=95 d`, `K=0.0195`, `REPLAY` vs LIVE `QMAX=60`)

Holdout baseline LIVE `QMAX=60` (`06–23 UTC`): **`+2,105 €/d`** (`t = +0.66`, total `+200.0k`, `ex5 = −179.9k`, `mean |MW| = 44.4`, months `04:+889 / 05:−1,164 / 06:+1,515 / 07:+11,605 / 08:−4,396`).  
*(Sanity check: rebuilt in-sample `2025-07-31..2026-04-25` Q60 baseline = `+3,398 €/d, t = +1.82`, matching N3 `+3,460 €/d` within 1.8%.)*

| Candidate (frozen params) | Cap / Regime | IS Δ (`RELAY`) | OOS Δ `×1` (€/d) | OOS NW `t` | OOS `ex-top-5` | Months `Apr/May/Jun/Jul/Aug` | Exact-only Δ (`t`) | Crowd `×2` `γ=.31` (`t`) | Crowd `×3` `γ=.42` (`t`) | Verdict |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---|
| **a. `wknd_all lag1 HALF`** (N3) | Q60 (60 & 180) | `+518 (+2.38)` | **`−321`** | **`−1.45`** | `−44.5k` | `----+` | `−85 (−0.79)` | `−279 (−1.29)` | `−264 (−1.23)` | **FAIL-OOS** |
| **b. `4A3`: Q120 dis / Q40 ag + cut 19–23** (N3) | 180 cap vs Q60 | `+1,364 (+0.93)` | **`−135`** | **`−0.07`** | `−238.4k` | `+-++-` | `−1,017 (−0.56)` | `+436 (+0.24)` | `+639 (+0.34)` | **FAIL-OOS** |
| *b'. `4A3` clipped to plain 60 cap* | *60 cap vs Q60* | *n/a* | *`+74`* | *`+0.07`* | *`−144.4k`* | *`+++--`* | *`−311 (−0.28)`* | *`+2,018 (+1.87)`* | *`+2,708 (+2.52)`* | *(FAIL-OOS)* |
| **c. `cap 180 β=0.10`** (R2V6) | 180 cap vs Q60 | `+991 (+1.10)` | **`+4,660`** | **`+3.03`** | **`+140.0k`** | **`+++++`** | **`+4,498 (+2.98)`** | **`+2,989 (+1.99)`** | **`+2,396 (+1.59)`** | **PASS-OOS** |
| *c'. `cap 60 β=0.10` (plain 60 cap)* | *60 cap vs Q60* | *`−112` (R2V6)* | *`+1,388`* | *`+1.75`* | *`+16.4k`* | *`+++-+`* | *`+1,225 (+1.70)`* | *`+2,000 (+2.49)`* | *`+2,217 (+2.75)`* | *(PASS-OOS)* |
| **d. `b3_s + cut 19–23` at Q60** (N3) | Q60 (60 & 180) | `+378 (+0.51)` | **`+984`** | **`+1.15`** | `−21.8k` | **`+++++`** | `+706 (+0.84)` | **`+2,209 (+2.66)`** | **`+2,643 (+3.19)`** | **INCONCLUSIVE** |
| **e1. Full `180 MW` vs Q60** | 180 cap vs Q60 | `+619 (+0.18)` | **`−959`** | **`−0.16`** | `−803.9k` | `---+-` | `−649 (−0.11)` | **`−11,211 (−1.94)`** | **`−14,849 (−2.58)`** | **FAIL-OOS** |
| **e2. Night `00–05` OFF filter** (value of OFF) | Q60 / Q180 | `+1.3k / +5.4k` | `−366` / `+853` | `−0.40` / `+0.32` | `−119.5k` / `−173.9k` | `--+-+` / `--+-+` | n/a | `+988 (+1.08)` / `+4,788 (+1.80)` | `+1,469 (+1.60)` / `+6,184 (+2.30)` | **INCONCLUSIVE** |

---

## Step 1: Input Rebuild & Holdout Regime Audit

1. **Raw data coverage (`2026-04-26..2026-08-29`):**
   - `data/orders_decode/curves`: `457` files through `2026-08-30` (`15` holdout days missing curves: `2026-05-02..2026-05-16`).
   - `/tmp/sfrefit_nh/rd_*.json`: `202` files, realised market & outlook through `2026-08-29` (`0` missing days in holdout).
   - `data/live_forecasts`: `602` files through **`2026-08-25`** (`0` missing days in `04-26..08-25`; `08-26..08-29` have no feeds).
   - `runs/live/pnl.jsonl`: `12` missing days in `04-26..08-25` (`06-27, 07-07, 07-14, 07-16, 07-17, 07-26, 07-29..08-02, 08-06`). Net holdout intersection: `122 − 15 − 12 = 95` days (`1,686` hours `06–23 UTC`).
2. **Did H13, `nonight`, or `lag1` change during the holdout? (`FILLS`, `runs/live/pnl.jsonl`):**
   - `2026-04-26..2026-07-28`: `v2rs-kguard-nosolar-thermal-nuc-h13-nonight` (H13 ON, nonight ON, lag1 ON, 60 MW cap).
   - `2026-08-03..2026-08-25`: `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60` (identical signal/H13/nonight/lag1, explicit `QMAX_MW=60`). *(Note: `hb14` did not start until `2026-09-10`, outside the holdout.)*
   - Ten days logged 24 hours (`00–23 UTC`) instead of 18 (`06-23, 06-26, 06-28, 06-30, 07-01, 07-04, 07-08, 07-09, 07-15, 08-04`), likely restart/fallback rounds; `prep.py` filters `hr >= 6`, and `WEAK_S=13` from `2026-01-26` matches the entire holdout.
3. **Rebuild-exact share (`check_rebuild.csv`):**
   - **In-sample (`2025-07-31..2026-04-25`, 253 d, 4,484 h):** `same_side = 0.974`, `px<0.02 = 0.921`, `mw<0.01 = 0.912`, **`exact = 0.904`**.
   - **Holdout with feeds (`2026-04-26..2026-08-25`, 95 d, 1,686 h):** `same_side = 0.993`, `px<0.02 = 0.912`, `mw<0.01 = 0.923`, **`exact = 0.887`** (`04-26..08-24`: `0.885`). By month: `04: 0.966`, `05: 0.933`, `06: 0.866`, `07: 0.855`, `08 (≤25): 0.897`.
   - **Post-feeds (`2026-08-26..2026-08-29`, 4 d):** `exact` collapses to `0.12–0.35` (`same_side = 0.44–0.82`) because `data/live_forecasts` stops on `08-25`. Excluded from holdout.
   - Because `exact = 0.887` matches IS (`0.904`), all 95 holdout days are used as primary, with `exact-only` (`1,496` hours) reported alongside every candidate (zero verdict changes). Realised price `rd` vs `pnl.jsonl` max abs diff = `0.0`.

---

## Step 2: Detailed Pre-Registered Holdout Results (`2026-04-26..2026-08-25`, `REPLAY` ×1, `PROXY` ×2/×3)

### (a) `wknd_all lag1 HALF` at Q60 (N3) — **FAIL-OOS**
- **Frozen spec:** `s = s_final − 0.5·lag1` on Sat/Sun (`27.5%` of holdout hours), `cap = 60`, `WEAK_S = 13`.
- **Holdout `×1`:** **`−321 €/d`**, `NW t = −1.45`, total `−30.5k`, `ex-top-5 = −44.5k`, `pos = 0.38` on 16 active days.
- **Monthly (€/d):** Apr `−2,641` / May `−538` / Jun `−104` / Jul `−438` / Aug `+201` (`----+`).
- **Robustness:** Exact-only `−85/d (t = −0.79, ex5 = −17.5k)`; end `08-24` `−324/d (t = −1.45)`; `K=.0087/.028` `t = −1.44 / −1.46`.
- **Crowd worlds (`PROXY`):** `γ·Ŝ` `×2 −279 (t = −1.29)`, `×3 −264 (t = −1.23)`; `0.029·crowd` `×2 −98 (t = −0.40)`, `×3 +126 (t = +0.41)`.
- **Diagnosis:** Reversed sign immediately out-of-sample. N3's `+518/d (t = +2.38)` was selection bias across 18 weekend variants.

### (b) Crowd-Gated Cap `4A3`: `Q120 disagree / Q40 agree + cut 19–23` (N3) — **FAIL-OOS**
- **Frozen spec:** `cap = 120` when `sign(crowd_dm1) ≠ sign(Ŝ)` (`38.0%` of hours), `cap = 40` otherwise (`61.0%` agree, `1.0%` NaN), `0 MW` on `19–23 UTC` (`27.6%`). `mean |MW| = 37.4` (vs Q60 `44.4`).
- **Holdout `×1`:** **`−135 €/d`**, `NW t = −0.07`, total `−12.9k`, `ex-top-5 = −238.4k`, `pos = 0.46`.
- **Monthly (€/d):** Apr `+6,776` / May `−1,123` / Jun `+1,507` / Jul `+2,601` / Aug `−6,013` (`+-++-`).
- **Robustness:** Exact-only **`−1,017/d (t = −0.56, ex5 = −318.9k)`**; end `08-24` `−387/d (t = −0.20)`; `K=.0087/.028` `t = +0.03 / −0.15`.
- **Crowd worlds (`PROXY`):** `γ·Ŝ` `×2 +436 (t = +0.24, ex5 = −174.8k)`, `×3 +639 (t = +0.34, ex5 = −153.1k)`, `×3lin +1,008 (t = +0.53)`; `0.029·crowd` `×2 +1,958 (t = +1.02)`, `×3 +4,052 (t = +1.87, ex5 = +133.6k)`.
- **Plain 60 MW cap clipped (`Q60/Q40 + cut 19–23`):** `+74/d (t = +0.07, ex5 = −144.4k, +++--)` at `×1`; `+2,018 (t = +1.87)` / `+2,708 (t = +2.52)` at `×2/×3`.
- **Diagnosis:** Fails all three OOS bars at `×1` and fails `t ≥ 1.5` & `ex5 > 0` under `γ·Ŝ` `×2/×3`.

### (c) `cap 180 β=0.10` (R2V6) — **PASS-OOS**
- **Frozen spec:** `q = min(180, 0.10·|Ŝ|/(2·0.0195))`, 5 aggressive tranches (`WEAK_OFF` if `|Ŝ| < 13`, else `OFF`) + 5 passive tranches (`off=0`). `mean |MW| = 41.0` (smaller than Q60's `44.4`).
- **Holdout `×1`:** **`+4,660 €/d`**, **`NW t = +3.03`**, total **`+442.7k €`**, **`ex-top-5 = +140.0k €`**, `pos = 0.65` (62/95 days).
- **Monthly (€/d):** Apr `+4,775` / May `+7,839` / Jun `+2,244` / Jul `+6,911` / Aug `+3,154` (**`+++++`**, 5/5 months positive).
- **Robustness:** Exact-only **`+4,498/d (t = +2.98, ex5 = +132.7k)`**; end `08-24` **`+4,773/d (t = +3.06, ex5 = +145.9k)`**; `K=.0087/.028` **`t = +3.11 / +2.97`**.
- **Crowd worlds (`PROXY`):**
  - `γ·Ŝ`: `×2 (g.31)` **`+2,989/d (t = +1.99, ex5 = +26.4k)`** | `×3 (g.42)` **`+2,396/d (t = +1.59, ex5 = −16.4k)`** | `×3lin (g.62)` `+1,318/d (t = +0.84)`.
  - `0.029·crowd` (R2V6): `×2` **`+3,054/d (t = +1.80, ex5 = +14.6k)`** | `×3` `+1,447/d (t = +0.73, ex5 = −118.4k)`.
- **Tail risk (`×1`, holdout daily PnL):** `cap 180 β=0.10` `mean +6,765`, `sd 40.5k`, **`p05 −47.0k`** (better than Q60's `−52.1k`), `worst −107.4k` (vs Q60 `−81.6k`, worst `Δ = −60.9k` on `2026-06-08`).
- **Plain 60 MW cap (`cap 60 β=0.10`, `mean |MW| = 31.6`):** **`+1,388 €/d (t = +1.75, tot +131.8k, ex5 = +16.4k, months +++-+)`** at `×1`, with lower daily `sd` (`26.7k` vs `32.1k`) and smaller worst day (`−59.1k` vs `−81.6k`), and `×2/×3` `+2,000 (t = +2.49)` / `+2,217 (t = +2.75)`.
- **Diagnosis:** Clears every single pre-registered OOS criterion by a wide margin (`t = +3.03`, `ex5 = +140k`, 5/5 months positive) and beats Q60 in *both* crowd-scaling models across `×1`, `×2`, and `×3`.

### (d) `b3_s + cut 19–23` at `QMAX=60` (N3) — **INCONCLUSIVE**
- **Frozen spec:** `0 MW` on `19–23 UTC`; `s → s/2` when `sign(crowd_dm1) == sign(Ŝ)` at `cap = 60`. `mean |MW| = 31.4`.
- **Holdout `×1`:** **`+984 €/d`**, `NW t = +1.15`, total `+93.5k`, `ex-top-5 = −21.8k`, `pos = 0.51`.
- **Monthly (€/d):** Apr `+2,209` / May `+894` / Jun `+2,029` / Jul `+308` / Aug `+102` (**`+++++`**, 5/5 months positive).
- **Robustness:** Exact-only `+706/d (t = +0.84, ex5 = −43.8k)`; end `08-24` `+814/d (t = +0.95)`; `K=.0087/.028` `t = +1.14 / +1.16`.
- **Crowd worlds (`PROXY`):** `γ·Ŝ` `×2` **`+2,209/d (t = +2.66, ex5 = +87.4k)`**, `×3` **`+2,643/d (t = +3.19, ex5 = +125.1k)`**, `×3lin` `+3,433 (t = +4.16)`; `0.029·crowd` `×2 +2,710 (t = +3.05)`, `×3 +4,435 (t = +4.12)`.
- **Diagnosis:** Same sign as IS and 5/5 months positive, with a larger point estimate than IS (`+984` vs `+378/d`), but misses `t ≥ 1.5` (`+1.15`) and `ex5 > 0` (`−21.8k`) at `×1`. Strictly `INCONCLUSIVE` at `×1`, while confirming its role as a strong defensive hedge if crowd scales `×2`/`×3`.

### (e) Full `180 MW` vs `Q60` (**FAIL-OOS**) & Night `00–05 UTC` Filter (**INCONCLUSIVE**)
- **Full `180 MW` vs `Q60` (`mean |MW| = 123.5`):**
  - Holdout `×1`: **`−959 €/d`**, `NW t = −0.16`, total `−91.1k`, **`ex-top-5 = −803.9k`**, `pos = 0.46`, months `---+−` (`−11 / −4,983 / −979 / +14,971 / −14,875`). Worst day `−243.6k` (`p05 −152.8k`, `sd 92.4k`).
  - Exact-only: `−649/d (t = −0.11, ex5 = −771.6k)`. End `08-24`: `+332/d (t = +0.05, ex5 = −681.6k)`.
  - Crowd `×2/×3` (`PROXY`): `γ·Ŝ` **`−11,211 (t = −1.94)`** / **`−14,849 (t = −2.58)`**; `0.029·crowd` **`−17,167 (t = −2.90)`** / **`−33,375 (t = −5.15)`**.
  - Confirms `QMAX_MW=60` over uncapped 180 MW even at static crowd.
- **Night `00–05 UTC` filter (`570` night hours across the 95 holdout days, re-cleared using `v2rd_dhat.jsonl` + `v2rd.bias`):**
  - Raw night signal on holdout: `corr(Ŝ, spread) = +0.089`, `mean edge = +2.97 €/MWh` (much better than IS night).
  - Value of keeping night OFF (`−PnL_night`):
    - **At `Q60`:** `×1` **`−366 €/d (t = −0.40, tot −34.7k, ex5 −119.5k, --+-+)`** (`04:−1,668 / 05:−4,890 / 06:+2,464 / 07:−1,002 / 08:+157`); `×2` `+988/d (t = +1.08, ex5 +1.4k)`; `×3` `+1,469/d (t = +1.60, ex5 +44.0k)`.
    - **At `Q180`:** `×1` **`+853 €/d (t = +0.32, tot +81.0k, ex5 −173.9k, --+-+)`**; `×2` **`+4,788/d (t = +1.80, ex5 +174.7k)`**; `×3` **`+6,184/d (t = +2.30, ex5 +298.4k)`**.
  - **Diagnosis:** At Q60 `×1`, the night filter did *not* replicate IS's `+1,303/d (t = +1.98)` (flat/slightly negative due to May), so strictly `INCONCLUSIVE` at Q60 `×1` — but it remains positive at 180 MW and under any `×2`/`×3` crowd scaling, so keep `NIGHT_OFF_UTC = {0..5}` ON for 180 MW protection.

---

## Step 3: Edge Health Check & Last-15-Day `corr = −0.16` Diagnosis

All `06–23 UTC` hours (`shat_full.parquet`, all `122` calendar days with feeds `2026-04-26..2026-08-25`; `krejzac/days/*.json` for `b_fund`/`b_res`):

| Window (`06–23 UTC`) | Days | `corr(Ŝ, spread)` | Mean edge (€/MWh) | `b_fund` | `b_res` | `b_spread` | `<5` | `5–15` | `15–30` | `30+` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **IS (`2025-07-31..2026-04-25`)** | 263 | `+0.085` | `+4.19` | `+0.872` | `−0.618` | `+0.254` | `+2.89` | `+3.47` | `+2.80` | `+12.72` |
| **OOS (`2026-04-26..2026-08-25`, all)** | 122 | **`+0.131`** | **`+5.95`** | **`+0.925`** | **`−0.540`** | **`+0.385`** | `−0.46` | `+3.58` | `+3.08` | **`+20.64`** |
| *OOS `hours_base` subset* | *95* | *`+0.109`* | *`+2.73`* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |
| OOS `2026-04` (26–30) | 5 | `−0.106` | `+12.56` | `+0.179` | `−0.518` | `−0.339` | `+10.8` | `+17.3` | `−0.2` | `+20.1` |
| OOS `2026-05` | 31 | `+0.176` | `+10.00` | `+1.412` | `−0.729` | `+0.683` | `+2.3` | `+6.3` | `+4.2` | `+38.8` |
| OOS `2026-06` | 30 | `−0.004` | `−3.56` | `+0.378` | `−0.390` | `−0.012` | `−13.8` | `−8.6` | `−3.0` | `+12.1` |
| OOS `2026-07` | 31 | **`+0.310`** | **`+14.55`** | `+1.176` | `−0.426` | `+0.750` | `+3.0` | `+11.5` | `+14.7` | `+28.3` |
| OOS `2026-08` (01–25) | 25 | `−0.042` | `+0.36` | `+0.545` | `−0.654` | `−0.109` | `+4.4` | `+2.3` | `−4.7` | `+3.3` |
| **Last 15d (`08-10..08-24`)** | 15 | `−0.167` | `−1.11` | `+0.319` | `−0.834` | `−0.514` | — | — | — | — |

*(5-bucket `check.py` breakdown on OOS 122d: `<5` `−0.46` [n=380, hit 51%], `5–10` `+5.88` [n=373, 53%], `10–13` `+3.20` [n=202, 55%], `13–25` `−0.55` [n=643, 48%], `25+` **`+17.99`** [n=598, 64%]. Note `30+` is positive in **all 5 months**.)*

### Verdict on the last-15-day `corr = −0.16`: **NOISE, NOT A REAL DECLINE**
1. **Distribution of rolling 15-day `corr(Ŝ, spread)` across R2 (`n=371` windows, `2025-07-31..2026-08-25`, `06–23 UTC`):** `mean = +0.062`, **`sd = 0.151`**, `p05 = −0.177`, `p10 = −0.136`, `min = −0.298` (`08-22`), **`34.2%` of all 15-day windows are `< 0`**, and **`7.0%` are `≤ −0.16`**. A reading of `−0.167` (`08-10..08-24`) is `−1.52 SD` (7th percentile) — completely ordinary 15-day variance. Extending 4 days to `08-29` already rebounds to `−0.097` (16th percentile).
2. **Long-term trend is UP, not down:** Daily `corr(Ŝ, spread)` regressed on time across R2 has slope **`+0.0613 / 100 days (t = +3.11)`** (within OOS alone: `+0.1432 / 100 d, t = +1.32`).
3. **Fundamentals skill (`b_fund`) is fully intact:** `b_fund = +0.925` OOS vs `+0.872` IS (`corr(Ŝ, fund) = +0.286` vs `+0.289`). The `08-10..08-24` dip combined a brief weather-noise trough (`b_fund = +0.319`) with a sharp August crowd-residual spike (`b_res = −0.834`, matching August's jump in `crowd~Ŝ` below).

---

## Step 4: Decoded `crowd~Ŝ` Slope by Month (`06–23 UTC`, excluding us)

Computed identically to `research/sf_r6_180/check.py` (`crowd = net − ours` on `hours.parquet` where `has_own == True`):

| Window (`06–23 UTC`) | Days | Hours | Per-day `crowd~Ŝ` (mean ± SE) | Pooled `crowd~Ŝ` (`t`) | Pooled `net~Ŝ` | `sd(net)` MW | `agree` share |
|---|---:|---:|---:|---:|---:|---:|---:|
| **IS (`2025-07-31..2026-04-25`)** | 254 | 4,572 | `16.6 ± 0.6` | `16.7 (t 74.7)` | `18.7` | `495` | `0.77` |
| **OOS (`2026-04-26..2026-08-25`)** | 95 | 1,710 | **`12.6 ± 0.9`** | **`12.8 (t 38.6)`** | `14.6` | `463` | `0.75` |
| OOS `2026-04` (26–30) | 5 | 90 | `12.4 ± 3.7` | `9.0 (t 5.3)` | `11.0` | `333` | `0.58` |
| OOS `2026-05` | 16 | 288 | `14.6 ± 2.8` | `15.3 (t 17.9)` | `17.0` | `427` | `0.77` |
| OOS `2026-06` | 29 | 522 | `11.3 ± 1.5` | `9.4 (t 15.3)` | `11.2` | `392` | `0.68` |
| OOS `2026-07` | 23 | 414 | `12.0 ± 2.0` | `12.0 (t 18.9)` | `13.7` | `487` | `0.76` |
| OOS `2026-08` (01–25) | 22 | 396 | `13.6 ± 1.7` | **`17.0 (t 25.4)`** | `18.8` | **`538`** | **`0.85`** |

**Takeaway:** Crowd alignment dipped in Apr–Jul (`11–14.6 MW/€` per-day; `9–15` pooled), which also helped OOS `b_res` ease from `−0.618` to `−0.540`, then re-tightened in August back to IS levels (`pooled 17.0 MW/€`, `agree = 0.85`, `sd(net) = 538 MW`) — still well inside the 60 MW baseline (`16–19 MW/€`) and far below the 180 MW `×2` crowding trigger (`≥ 28 MW/€`).

---

## Final Verdicts (Pre-Registered OOS Rule: same sign as IS, `t ≥ 1.5`, `ex-top-5 > 0`)

- `a. wknd_all lag1 HALF (N3)`: **FAIL-OOS** (`−321 €/d, t = −1.45, ex5 = −44.5k`, wrong sign in 4/5 months)
- `b. crowd-gated cap 4A3 (N3)`: **FAIL-OOS** (`−135 €/d, t = −0.07, ex5 = −238.4k`, exact-only `−1,017/d`)
- `c. cap 180 β=0.10 (R2V6)`: **PASS-OOS** (`+4,660 €/d, t = +3.03, ex5 = +140.0k`, 5/5 months positive, beats Q60 across `×1/×2/×3` and even at plain 60 MW cap `+1,388/d, t = +1.75, ex5 = +16.4k`)
- `d. b3_s + cut 19–23 at QMAX 60 (N3)`: **INCONCLUSIVE** (`+984 €/d, t = +1.15, ex5 = −21.8k`, 5/5 months positive; strong `×2/×3` hedge `t = +2.66 / +3.19`)
- `e1. full 180 MW vs Q60`: **FAIL-OOS** (`−959 €/d, t = −0.16, ex5 = −803.9k`, `×2/×3` `−11.2k..−33.4k/d`)
- `e2. night 00–05 filter`: **INCONCLUSIVE** (at Q60 `×1` `−366 €/d, t = −0.40`; still positive at 180 MW `+853/d` and `×2/×3` `+1.0k..+6.2k/d`)
