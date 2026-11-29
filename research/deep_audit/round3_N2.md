# Round 3 Deep Audit (N2): Red-Team of R2 Verification Evidence (R2V1–R2V7)

**Author:** N2 (research sub-agent, read-only). **Date:** 2026-11-29.
**Scope:** Red-team audit of `r2verify_R2V1..R2V7.md`, their scripts in `r2v_*/`, `bot/strategy.py`, and `research/sf_r6_180/check.py`. Nothing under `bot/` was modified, no service touched, nothing committed.
**Scratch scripts:** `/tmp/r3_N2/{reconcile_180.py, check_r2v1_dayonly.py, audit_models.py}` (re-run on cached R2V1/R2V6/sf_r5_nh artifacts).
**Provenance tags:** `REPLAY` = live-curve re-clear via `clear_book` + own-impact `K_self`; `FILLS` = logged `pnl.jsonl`; `PROXY` = modelled/extrapolated scenario (e.g. crowd scaling); `RELAY` = figure copied from an earlier report without re-running.

---

## Executive Headline & Conclusions

| # | Question / Candidate | Bottom-Line Verdict | Evidence Grade | Key Quantitative Basis |
|---|---|---|---|---|
| 1 | **180 MW baseline gap** (R2V1 `+21k` tot vs R2V6 `+4.1k/d`) | **Reconciled to the euro.** Not a `K` bug — R2V1 failed to exclude already-disabled night hours `00–05 UTC` (`−1,208k €` at 180 MW). | **HIGH** | `REPLAY`: stripping `00–05 UTC` moves R2V1 180 MW baseline from `+20,963 €` (`+93/d`) to **`+1,229,408 €` (`+5,440/d`)**; extra 18 days `04-08..04-25` in R2V6 (`−143,402 €`) + minor Ŝ/H13 diffs (`−53k €`) reconcile the rest to R2V6's `+1,032,655 €` (`+4,082/d`). |
| 2 | **Modelling assumptions** (`K_self` & static crowd) | **`K_self = 0.0195` is algebraically right; `K_self = 0.028/0.029` double-counts `K_DA`; static crowd is a fatal distortion at 180 MW.** | **HIGH** | `REPLAY`: `clear_book` already applies `K_DA = 0.0071 €/MWh/MW` (`+2,386/d` cost at Q180), so `K_self = 0.0195` gives total `0.0266` (correct), while `0.028/0.029` gives `0.035–0.036` (double-counted). Static-crowd Q180 breaks even vs Q60 at `γ = 0.03` (<10% of ×2 crowd, `PROXY`). Crowd ×3 models disagree by 2–3× and **flip `β=0.10` vs Q60**. |
| 3 | **Deployed `QMAX_MW=60`** (`bot/strategy.py:32`) & `check.py` | **Robust vs Q180; vulnerable to ×2–×3 crowding (too big) or flat crowd + low K (minor regret). Detectable in 5–10 days via `crowd~Ŝ`, NOT PnL. `check.py` has 4 bugs under `QMAX_MW=60`.** | **HIGH** (vs Q180) / **MODERATE** (exact cap) | `REPLAY`: 10-day `(Q180−Q60)` PnL SE is `18,446 €/d` (zero power). `crowd~Ŝ` 5d/10d SD is `4.1 / 2.7 MW/€` around `16.0 MW/€` (>5σ for ×2 crowd in 5 days). `check.py --cap 180` breaks book validation, compares against cap-180 baseline, and ignores `shat_final.jsonl`. |
| 4a | **SHADOW: `cons75`** (R2V1) | **KILL** | **HIGH** (no deploy) / **MODERATE-HIGH** (kill) | `REPLAY` (re-run on live `06–23 UTC` only): night-hour bug inflated R2V1's pass. On `06–23`: 60 MW drops to `+452/d (t 2.10, ex5 +19k, 89% in Nov–Jan, Feb–Apr +2k t 0.10)`; **180 MW fails both bars (`+1,430/d, t 1.98, 2/3 blocks: −1k/+299k/+25k`)**. Far below Bonferroni `t ≈ 2.9`. |
| 4b | **SHADOW: `b3`** (R2V5, `Ŝ/2` on lag-1 crowd agree) | **MORE TESTING** (passive shadow only if cap > 60; **KILL at Q60**) | **HIGH** (no deploy) / **LOW** (edge) | `REPLAY`: 60 MW `+190/d (t 0.55, ex5 −34k, +/+/+)`; 180 MW `+1,837/d (t 1.56, ex5 +162k, +/+/+)`, of which `~59%` (`+1,084/d`) is plain uniform halving. Fails Bonferroni (`t ≪ 2.9`). |
| 4c | **SHADOW: `evening 19–23 cut at 180`** (R2V2) | **KILL at Q60** (free monitor only if cap raised to 180) | **HIGH** (no deploy) | `REPLAY`: 60 MW `+321/d (t 0.51, ex5 −75k)`; 180 MW `+2,266/d (t 1.29, ex5 +122k, 3/3)`. Fails `t ≥ 2` and Bonferroni (`2.9`). |
| 4d | **SHADOW: `low-confidence half`** (R2V2, C1/C1b) | **KILL** | **HIGH** (no deploy) / **MODERATE-HIGH** (kill) | `REPLAY`: 60 MW `+457/d (t 0.97, ex5 −23k)`; 180 MW `+2,719/d (t 2.27, 2/3 blocks)` **reverses to `−1,004/d` in the latest block (Feb–Apr)**. Fails block rule and Bonferroni (`2.9`). |
| 4e | **SHADOW: `β=0.10 at cap 180`** (R2V6) | **MORE TESTING** (top shadow candidate on live 180 MW days; **DO NOT DEPLOY**) | **HIGH** (no deploy) / **MODERATE** (shadow) | `REPLAY` vs Q60: `+991/d (t 1.10, ex5 −135/d, +/+/+)`, worst Δ day `−67k`, level worst `−190k` vs `−122k`. **NOT risk-dominant under R2V3 `γ·Ŝ` crowd ×3 (`−575/d` vs Q60)** because it trades `98–163 MW` on `|Ŝ|>30`. Fails Bonferroni (`2.9`). |
| 4f | **SHADOW: `V6`** (R2V3, `Ŝ − 0.0145·net_hat`) | **MORE TESTING** (keep in `check.py` passive scoring; **DO NOT DEPLOY**) | **HIGH** (no deploy) / **LOW-MODERATE** (shadow) | `REPLAY` (×1 data): 60 MW `+525/d (t 0.95, ex5 −29k, +/+/−)`; 180 MW `+2,500/d (t 1.68, min t 1.43, +/+/+)`. Crowd ×2/×3 `t > 2.4` are mechanical `PROXY` artifacts. Fails `t ≥ 2` and Bonferroni (`2.9`). |

**Bottom line across all ~158+ R2V variants (~200+ including prior studies):** **Zero candidates clear the Bonferroni bar (`t ≈ 2.9`) on live-hours `REPLAY` data.** Keep `QMAX_MW=60` live, fix `check.py` before scoring 180 MW days, and do not deploy any shadow candidate.

---

## 1. Reconciliation of the 180 MW Baseline Across R2V1–R2V7

**Evidence Grade: HIGH** (exact hour-by-hour reconciliation from `/tmp/r2v_R2V1/hourly.csv` and `/tmp/r2v_R2V6/runs.pkl` via `/tmp/r3_N2/reconcile_180.py`).

### The apparent contradiction
- **R2V1 (`r2verify_R2V1.md:29`):** 180 MW baseline = **`+20,963 €` total (`+93 €/d` over 226 days)** (`REPLAY`, `K=0.0195`).
- **R2V6 (`r2verify_R2V6.md:11`):** 180 MW baseline = **`+4,082 €/d` (`+1,032,655 €` total over 253 days)** (`REPLAY`, `K=0.0195`).
- **R2V4 / R2V5 / R2V7:** 180 MW baseline = **`+4,117 €/d` (`+1,041,600 €` over 253 days)** (`REPLAY`, `K=0.0195`).
- **R2V3 (`r2verify_R2V3.md:13, 37`):** 180 MW baseline = **`+4.1k/d`** (`REPLAY`, `K=0.0195`).

### Exact decomposition of the `−1,011,692 €` gap (R2V1 minus R2V6)

All numbers below are `REPLAY` (`K_self = 0.0195`):

| Component | Hours / Days | 60 MW Δ (€) | 180 MW Δ (€) | Share of 180 MW gap | Explanation |
|---|---:|---:|---:|---:|---|
| **R2V1 reported baseline (00–23 UTC)** | 4,332 h / 226 d | `+517,732` (`+2,291/d`) | **`+20,963`** (`+93/d`) | — | Includes `00–05 UTC` whenever logged |
| **1. Remove night hours `00–05 UTC`** | −872 h (170 d) | `+331,381` | **`+1,208,445`** | **+119.4%** | **`nonight` bug in R2V1.** Night hours lost `−7,109 €/d` at 180 MW (`−1,949 €/d` at 60 MW); already OFF live (`bot/strategy.py:28`). |
| → **R2V1 day-only (`06–23 UTC`)** | 3,460 h / 226 d | `+849,113` (`+3,757/d`) | **`+1,229,408`** (`+5,440/d`) | — | Actually *higher* than R2V6! |
| **2. Extra 18 days `2026-04-08..04-25`** | +320 h / 18 d | `−2,279` | **`−143,402`** | **−14.2%** | R2V1 cache (`research/live_impact/cache`) ended `04-07`; R2V6 (`hours_base.pkl`) runs to `04-25`. Those 18 days lost `−7,967 €/d` at 180 MW. |
| **3. Matched `06–23` hours: Ŝ & H13 diff** | 3,365 h / 220 d | `−8,256` | **`−38,581`** | **−3.8%** | R2V1 uses logged `v2rb_shat.jsonl` + H13 (`WEAK_S=13`) on all days; R2V6 uses `shat_full.parquet` (`median \|ΔŜ\| = 1.99 €`) + H13 only from `01-26` (`−55,696 €` pre-`01-26`, `+17,115 €` post-`01-26`). |
| **4. Unmatched `06–23` hours `≤ 04-07`** | −95 h R1 / +799 h R6 | `+37,386` | **`−14,771`** | **−1.5%** | R1-only 95 h (`+37,907 €`) vs R6-only 799 h (`+23,136 €`; hours R1 dropped on shape-match `ptp(dd) ≤ 0.05`). |
| **→ R2V6 reported baseline (`06–23 UTC`)** | 4,484 h / 253 d | **`+875,963`** (`+3,462/d`) | **`+1,032,655`** (`+4,082/d`) | **100.0%** | Exact reconciliation. |

- **Why R2V6 (`+4,082/d`) vs R2V4/R2V5/R2V7 (`+4,117/d`, `Δ = −35 €/d`):** R2V6 (`beta_size.py:39`) sets `weak = 13.0 if day >= "2026-01-26" else 0.0` (matching live H13 rollout), whereas R2V4/R2V5/R2V7 apply `WEAK_S = 13.0` on all 253 days.
- **K convention was NOT the discrepancy:** all seven reports used `real - 0.0195 * (n - net_act) - pb`.
- **Major downstream consequence:** R2V1's inclusion of 872 disabled night hours did not just distort the baseline — it **created R2V1's headline pass for `cons75`** (see §4a below).

---

## 2. Audit of Modelling Assumptions (`K_self` & Crowd Reaction)

**Evidence Grade: HIGH** (measured directly on `hours_base.pkl` and R2V6 `runs.pkl` via `/tmp/r3_N2/audit_models.py`).

### 2.1 Is own-impact `K_self` applied correctly when scaling from 60 MW to 180 MW?
Formula used in R2V1–R2V7: $\text{PnL}_h = n \cdot \bigl(\text{realised} - K_{\text{self}} \cdot (n - n_{\text{act}}) - p_{\text{clear}}\bigr)$.

1. **Algebraic form (`n - n_act`): CORRECT.** Because observed `realised` already includes own impact `-K_self · n_act` (`corr(n_act, n60) = 0.9686`, mean `|n60 - n_act| = 2.54 MW`, `REPLAY`), `realised + K_self · n_act` recovers the zero-own-position counterfactual `real_0`, and `real' = real_0 - K_self · n`. Signs are exact for buys, sells, flips, and zero volume.
2. **At `K_self = 0.0195`: NO double-counting.**
   - `clear_book(p, Sb, Db, bk)` directly captures DA curve impact: measured on `hours_base.pkl` (`REPLAY`), moving from Q60 (`mean |n| = 47.4 MW`) to Q180 (`128.3 MW`) yields effective `K_DA = (pb180 - pb60)/(n180 - n60) = 0.00706 €/MWh/MW` mean (`0.00144` median, `0.01875` p90), costing `+306 €/d` at Q60 and `+2,386 €/d` at Q180.
   - `K_self = 0.0195` is specifically `K_real` (realised/imbalance slope, measured live at phase60 as `0.0205 ± 0.0021`, `RELAY` C9 §6), costing `+912 €/d` at Q60 and `+7,128 €/d` at Q180 (`REPLAY`).
   - Combined effective own-impact at `K_self = 0.0195` is **`0.0266 €/MWh/MW`**, matching the ~`0.028` total spread impact.
3. **Bug in the "high K" sensitivity checks (`K_self = 0.028 / 0.029` in R2V2–R2V6): DOUBLE-COUNTS `K_DA`.**
   - `0.028–0.029` is `K_total = K_DA + K_real` (`RELAY` C9 §6). Applying `0.028/0.029` *on top of* `clear_book` (`K_DA = 0.0071`) implies a total own-impact of **`0.0351–0.0361 €/MWh/MW`**, unfairly penalizing 180 MW in the high-K columns. (The true high-K sensitivity for `K_real` should be `~0.023–0.024`, not `0.029`.)
4. **Linearity assumption:** `K_self` is assumed linear from `47 MW` to `128–180 MW`. If imbalance-price impact is convex at larger volumes, `0.0195` slightly *understates* own impact at 180 MW.

### 2.2 Is the crowd held fixed, and how much does crowd reaction change conclusions?
- **Yes — EVERY `REPLAY` table in R2V1, R2V2, R2V4, R2V5, and the ×1 columns of R2V3/R2V6/R2V7 holds the other 20 teams completely frozen at 60 MW volumes.**
- **This is the dominant assumption at 180 MW** (far larger than any model tweak or `K_self` uncertainty):
  - Full-cap Q180 breaks even against Q60 at `γ = 0.03` (`PROXY`, R2V3) — i.e. **if the crowd grows by even 10% of a ×2 step, Q180 already loses to Q60.**
  - Under ×2–×3 crowd, Q180 swings from `+4.1k/d` (`REPLAY`) to **`−9.9k..−52.0k/d`** (`PROXY`).
- **CRITICAL RED-TEAM FINDING: The three crowd `PROXY` models in R2V3, R2V6, and R2V7 disagree by 2–3× AND reverse R2V6's `β=0.10` recommendation!**

| Book | `crowd ×1` (`REPLAY`) | R2V3 `γ·Ŝ` ×2 (`γ=0.31`, `PROXY`) | R2V3 `γ·Ŝ` ×3 lin (`γ=0.62`, `PROXY`) | R2V6 `0.029·crowd` ×2 (`PROXY`) | R2V6 `0.029·crowd` ×3 (`PROXY`) | R2V7 `res` ×3 (`PROXY`, `RELAY`) |
|---|---:|---:|---:|---:|---:|---:|
| **Q60 (live)** | `+3,462/d` | `−1,324/d` | `−6,111/d` | `−4,497/d` | `−12,456/d` | `−16,305/d` |
| **Q180 (uncapped)** | `+4,082/d` | `−9,881/d` | `−23,844/d` | `−18,977/d` | `−42,035/d` | `−53,366/d` |
| **cap 180 `β=0.10`** | `+4,454/d` | `−1,116/d` | **`−6,686/d`** | `−3,767/d` | **`−11,988/d`** | — |
| **Δ (`180 β=0.10 − Q60`)** | `+991/d` | `+208/d` | **`−575/d` (LOSES!)** | `+730/d` | **`+468/d` (WINS!)** | — |
| **cap 180 `β=0.15`** | `+5,472/d` | `−2,628/d` | `−10,727/d` | `−6,633/d` | `−18,737/d` | — |

- **Why `β=0.10` flips sign between R2V6 and R2V3:** On `hours_base.pkl` (`REPLAY`), in the 60 MW era, decoded `crowd·sign(Ŝ)` **saturated** around `540 MW` once `|Ŝ| > 30` (because other teams hit their 60 MW cap: `58.9 / 183.9 / 408.3 / 543.5 / 526.1 MW` across `|Ŝ|` buckets `0–5 / 5–15 / 15–30 / 30–60 / >60`). Meanwhile `β=0.10` trades `98.0 MW` on `|Ŝ| ∈ (30,60]` and `163.2 MW` on `|Ŝ| > 60` (vs Q60's `58.4` / `60.0 MW`). R2V6's `0.029·crowd` scales the *60-MW-saturated* crowd, under-taxing `|Ŝ|>30`; R2V3's `γ·Ŝ` assumes other teams **de-saturate** at 180 MW, taxing `β=0.10`'s `98–163 MW` bets and making `β=0.10` lose to Q60 (`−70/d` at ×3@0.68, `−575/d` at ×3 linear).
- **Missing DA-curve re-clearing:** None of R2V3/R2V6/R2V7 re-clear the DA curve with the scaled crowd. A ×2–×3 crowd also pushes DA clearing prices against our passive half (`FRAC=0.5`), which would reduce fills on the most crowded hours (partial self-protection) while worsening aggressive fill prices.

---

## 3. Robustness of Deployed `QMAX_MW=60` & Live Detection in 5–10 Days

**Evidence Grade:** **HIGH** that `QMAX_MW=60` dominates uncapped Q180; **MODERATE** on whether Q60 is exact optimal vs Q45 / Q90 / `β=0.10`.

### 3.1 How robust is `QMAX_MW=60` (`bot/strategy.py:32`)?
- Against uncapped Q180: **bulletproof.** Even at static crowd (`γ = 0`) and `K_self = 0.0195`, Q180 beats Q60 by only `+619 €/d` (`t = +0.18`, `ex5 = −596k`, `REPLAY`) while tripling daily 5th-percentile loss (`−46k → −130k`) and worst day (`−122k → −378k`). Any crowd growth >10% of ×2 makes Q180 lose severely (`−8.6k` to `−29.6k/d` vs Q60, `PROXY`).
- **Two plausible failure scenarios where `QMAX_MW=60` is wrong:**
  1. **Scenario A — Crowd does NOT scale AND `K_real` is low (`~0.008–0.015`):** Q60 is too small. Regret is **bounded and modest**: `~1.3–2.2k/d` vs Q90/Q120 and `~2.5–3.5k/d` vs Q180 (`REPLAY` at `K=0.0075`). Not catastrophic.
  2. **Scenario B — Crowd scales ×2 to ×3 (`crowd~Ŝ ≥ 32 MW/€`) — THE REAL DANGER:** Q60 is **still too big** and loses `−1.3k` to `−12.5k/d` (`PROXY`), requiring a cut to Q30–Q45 or gating off low-`|Ŝ|` buckets.

### 3.2 How to detect Scenario A or B live within 5–10 settled days
Measured on rolling 5-day (`n=249`) and 10-day (`n=244`) windows of R2 (`hours_base.pkl`, `REPLAY`, `/tmp/r3_N2/audit_models.py`):

- **PnL has ZERO power in 5–10 days — do NOT use PnL to judge Q60 vs Q180.**
  - Daily SD of Q60 = `31,778 €/d`; Q180 = `89,853 €/d`; paired `(Q180 − Q60)` = `58,333 €/d` (`REPLAY`).
  - SE of 10-day mean `(Q180 − Q60)` = **`18,446 €/d`** (`5d` SE = `26,087 €/d`). Even a `+3.5k/d` true edge gives `10d t = 0.19`.
- **Decoded crowd flow (`crowd~Ŝ` excluding us, and `sd(net)`) has HIGH power in 5–10 days:**
  - **60 MW baseline (`REPLAY`):**
    - `W = 5 days`: `crowd~Ŝ` mean `16.0`, SD `4.1` (`p10–p90: 10.9–21.4 MW/€`); `net~Ŝ` mean `18.1`, SD `4.3`; `sd(net)` mean `410`, SD `79 MW`.
    - `W = 10 days`: `crowd~Ŝ` mean `16.1`, SD `2.7` (`p10–p90: 12.8–19.7 MW/€`); `net~Ŝ` mean `18.2`, SD `2.9`; `sd(net)` mean `442`, SD `60 MW`.
  - **Actionable 5–10 day decision rules (using `crowd~Ŝ`, excluding our fixed 60 MW book):**
    - **Scenario B trigger (cut to Q30–Q45):** `crowd~Ŝ ≥ 28–30 MW/€` (or `sd(net) ≥ 750 MW`) over 5–10 days → **>3.5σ–5σ** proof of ×2+ crowding.
    - **Scenario A trigger (consider Q90 or `β=0.10` at 180):** `crowd~Ŝ ≤ 20 MW/€` over 10 days AND `|Ŝ|>25` realised edge not below 60 MW baseline (`~+12 €/MWh`).
  - **Caveat from `decode.py:15`:** `decode.extract_day` misses market-buy orders at the `1200 €` cap (they merge with inflexible load). Cross-check with the dashboard residual monitor (`sign·res` vs `sign·fund` by `|Ŝ|` bucket, R1 §5b) so cap-price buyers can't hide crowd growth.

### 3.3 Concrete bugs in `research/sf_r6_180/check.py` under deployed `QMAX_MW=60`
Auditing `research/sf_r6_180/check.py` reveals **4 bugs/gaps** that will break or mislead 180 MW live monitoring if run as-is (`--cap 180`):
1. **Single `--cap` conflates market cap and our book cap (`check.py:290, 294-296, 314, 400`):** `decode_day(..., a.cap)` needs `180` to decode other teams' 180 MW orders, but lines `295` and `314` assert our logged book has cap `180` (so every day will emit `WARN: logged book max 60.0 MW/hour does not fit cap 180` and `rebuild-exact share = 0.000`). Worse, step `[4]` sets the re-clear baseline `base = run(s, cap=180)` instead of our live `QMAX_MW=60` book (and `half size` becomes Q90, not Q30; Q60 is not even tested!). **Fix needed:** split `--market-cap` (for `decode_day`) and `--our-cap` (for book validation + step `[4]` baseline).
2. **Ignores `runs/live/shat_final.jsonl` (`check.py:180-196, 272-273`):** `bot/strategy.py:65-87` was explicitly written to log exact traded `s_hat`/`d_hat` to `shat_final.jsonl` for `sf_r6_180`, yet `check.py` never reads it and falls back to `invert_s()`.
3. **Uses `net~Ŝ` (including us) and iid `t` instead of `crowd~Ŝ` and HAC `t` (`check.py:200, 210, 339`):** With `QMAX_MW=60` fixed, `crowd~Ŝ` is the clean measure of rival scaling. Also lacks the R1 §5b residual monitor (`sign·res` by `|Ŝ|` bucket).
4. **Hard-coded ×3 crowd fallback on days 1–3 (`check.py:473`):** `net_hat_wf` uses `(cap/60.0)*(-111.7 + 18.0*s)` until 3 days settle, injecting an assumed ×3 crowd into V5/V6 on days 1–3.

---

## 4. Red-Team Verdict on Each SHADOW Candidate

**Multiple-testing context:** R2V1–R2V7 alone tested **~158 distinct candidate specifications** (R2V1: 15, R2V2: 27, R2V3: 20, R2V4: 7, R2V5: 22, R2V6: 13, R2V7: 54), most at 2 caps (~300+ cells), on top of ~50–100 prior research variants in `FINDINGS.md`. The Bonferroni one-sided α=0.05 bar after ~200 correlated variants is **`t ≈ 2.9`** (strictly independent: `3.48`). **No candidate clears `t ≈ 2.9` on live-hours `REPLAY`.**

### 4a. `cons75` (`Ŝ − 0.25·cons`, R2V1) — **VERDICT: KILL**
- **Evidence Grade:** **HIGH** against deployment; **MODERATE-HIGH** for kill.
- **Why R2V1's pass was an artifact (`REPLAY`, `/tmp/r3_N2/check_r2v1_dayonly.py`):**
  - **R2V1 as reported (`00–23 UTC`, incl. 872 disabled night hours):** 60 MW `+565/d (t +2.38, 3/3, ex5 +39k)`; 180 MW `+1,905/d (t +2.40, 3/3, ex5 +175k)`.
  - **Night hours alone (`00–05 UTC`, already OFF live):** 60 MW `+150/d (t +1.87, +25k)`; 180 MW `+632/d (t +2.25, +107k, 3/3)`.
  - **Corrected live hours (`06–23 UTC`, `nonight`):**
    - **60 MW:** `+452/d`, **`t = +2.10`**, total `+102k`, **`ex5 = +19k`** (81% from top 5 days). Blocks: Aug–Oct `+9k (t +0.53)`, **Nov–Jan `+91k (t +2.24)`**, **Feb–Apr 7 `+2k (t +0.10)`**. **89% of the entire gain is one winter block; the OOS block Feb–Apr is zero.**
    - **180 MW:** `+1,430/d`, **`t = +1.98` (FAILS `t ≥ 2`)**, `ex5 = +90k`, **blocks `2/3` (`−1k / +299k / +25k`) — FAILS `3/3` blocks**, 93% in Nov–Jan alone.
- **Prior/Bonferroni:** Fails Bonferroni (`2.10 / 1.98 ≪ 2.9`); history `V1` `t = 0.26` (`RELAY`), 20 MW `L1` `t = −2.82` (`RELAY`); requires refactoring `_v2r_core`. **Kill.**

### 4b. `b3` (`Ŝ/2` when D−1 decoded crowd day-mean agrees with `sign(Ŝ)`, R2V5) — **VERDICT: KILL at Q60 / MORE TESTING (low-priority shadow only if cap > 60)**
- **Evidence Grade:** **HIGH** against deployment; **LOW** for real edge.
- **Numbers (`REPLAY`, 253 d, `06–23 UTC`, `K=0.0195`, `RELAY` R2V5):**
  - **60 MW:** `+190/d`, **`t = +0.55`**, `ex5 = −34k`, blocks `+/+/+` (`+403 / +33 / +111`).
  - **180 MW (static crowd):** `+1,837/d`, **`t = +1.56`**, `ex5 = +162k`, blocks `+/+/+` (`+2,220 / +1,210 / +2,064`).
- **Red-team critique:** At our deployed `QMAX_MW=60`, `b3` is noise (`t = 0.55`, `ex5 < 0`). At 180 MW, uniform `Ŝ/2` on *every* hour already earns `+1,084/d (t +0.94, +/+/+)`, so `~59%` of `b3`'s 180 MW gain is plain size reduction — leaving only `~+750/d` crowd-specific excess (not significant). Cut-size response is non-monotone (`×0.75` gives `+14/d` at 60). Far below Bonferroni (`2.9`). Only redeeming feature is `+/+/+` at both caps plus a coherent disagree-control contrast (`+190` vs `−296` at 60). Worth a zero-cost shadow flag *only* if we later raise `QMAX > 60`; otherwise kill.

### 4c. `evening 19–23 cut at 180` (R2V2) — **VERDICT: KILL at Q60 (passive per-hour monitor only if cap raised to 180)**
- **Evidence Grade:** **HIGH** against deployment; **MODERATE** that 19–23 is weaker than core 11–16 hours.
- **Numbers (`REPLAY`, 253 d, `K=0.0195`, `RELAY` R2V2):**
  - **60 MW:** `+321/d`, **`t = +0.51`**, `ex5 = −75k`, blocks `+/+/+` (`+77 / +437 / +481`). (`FILLS` per-hour `19–23`: `−43` to `−134 €/d`.)
  - **180 MW (static crowd):** `+2,266/d`, **`t = +1.29`**, `ex5 = +122k`, blocks `+/+/+` (`+1,665 / +2,353 / +2,874`); 14/15 hour×block cells negative.
- **Red-team critique:** At `QMAX_MW=60`, `t = 0.51` with `ex5 = −75k` is completely indistinguishable from zero. Even at 180 MW, `t = 1.29` fails both `t ≥ 2` and Bonferroni (`2.9`). No action; `check.py` already monitors per-hour PnL for free.

### 4d. `low-confidence half size` (C1 / C1b, R2V2) — **VERDICT: KILL**
- **Evidence Grade:** **HIGH** against deployment; **MODERATE-HIGH** for kill.
- **Numbers (`REPLAY`, 253 d, `K=0.0195`, `RELAY` R2V2):**
  - **60 MW:** C1b (`day-mean |Ŝ| ≤ 12.2`) `+457/d (t +0.97, 2/3, ex5 −23k)`; C1 (`|day-mean Ŝ| ≤ 8.43`) `+312/d (t +0.81, 2/3, ex5 −64k)`.
  - **180 MW (static crowd):** C1b `+2,719/d (t +2.27, 2/3: +6,891 / +1,657 / −1,004, ex5 +332k)`; C1 `+2,394/d (t +2.44, 2/3: +5,793 / +1,331 / −427, ex5 +240k)`.
- **Red-team critique:** Fails at deployed Q60 (`t < 1`, `ex5 < 0`), fails the block-sign rule **specifically in the most recent block (Feb–Apr turns negative `−1,004/d`)**, fails Bonferroni (`2.27 / 2.44 < 2.9`), and is a crude day-level step function strictly dominated by continuous `β`-sizing if conviction scaling is ever wanted. **Kill.**

### 4e. `β=0.10 at cap 180` (`q = min(180, 0.10·|Ŝ|/(2K))`, R2V6) — **VERDICT: MORE TESTING (shadow-track on live 180 MW days; DO NOT DEPLOY)**
- **Evidence Grade:** **HIGH** against immediate deployment; **MODERATE** for shadow tracking.
- **Numbers (`REPLAY`, 253 d, `06–23 UTC`, `K=0.0195`, paired Δ vs live Q60, R2V6 + `/tmp/r3_N2/audit_models.py`):**
  - **Crowd ×1 (`REPLAY`):** `+991/d`, **`t = +1.10`**, **`ex5 = −135/d` (`−34k` total)**, blocks `+/+/+`, mean filled MW `37.4` (vs Q60 `47.4`), worst Δ day `−67k`, level worst day `−190k` vs Q60 `−122k`.
  - **Crowd ×3 (`PROXY`):** R2V6 `0.029·crowd` gives `+468/d` vs Q60, **but R2V3 `γ·Ŝ` gives `−575/d` (loses to Q60!)** because `β=0.10` bets `98–163 MW` on `|Ŝ|>30` hours.
  - **Calibration failure:** Honest walk-forward `β` (R2V6) picks median `0.27`, not `0.10`, and drops to `+875/d (t 0.32, ex5 −2,026/d)`.
- **Red-team critique:** R2V6's "DEPLOY-CANDIDATE (risk-dominant over Q60)" verdict is **overstated**: `t = 1.10` (far below `2.9`), `ex5 < 0`, 56% larger worst-day loss (`−190k` vs `−122k`), and NOT risk-dominant once 180 MW crowding de-saturates on `|Ŝ|>30` hours. However, it is the **single best structural candidate to shadow-track** on real 180 MW curves: if 10 settled 180 MW days show `|Ŝ|>30` hours remain strongly positive (`crowd~Ŝ ≤ 20–24 MW/€`), `β=0.10` is the cleanest upgrade path over flat Q60.

### 4f. `V6` (`Ŝ − 0.0145·net_hat`, R2V3 / `sf_r6_180/check.py`) — **VERDICT: MORE TESTING (keep in `check.py` passive scoring; DO NOT DEPLOY)**
- **Evidence Grade:** **HIGH** against deployment; **LOW-MODERATE** for shadow testing at 180 MW.
- **Numbers (`REPLAY`, 253 d, `06–23 UTC`, `K=0.0195`, `RELAY` R2V3):**
  - **60 MW:** `+525/d`, **`t = +0.95`**, **`ex5 = −29k`**, blocks `+/+/−` (Feb–Apr negative).
  - **180 MW (`nh ×1`, crowd ×1 data):** `+2,500/d`, **`t = +1.68`** (min t across K `1.43`), `ex5 = +137k`, blocks `+/+/+`. (`nh ×3` at crowd ×1: `+1,100/d, t +0.17`.)
  - **180 MW (crowd ×2 / ×3 `PROXY`):** `+3.6k (t 2.41)` / `+4.6k (t 3.14)` — **mechanical `PROXY` consequence**, not data evidence (any `Ŝ`-shrinking rule wins when `γ·Ŝ` taxes `Ŝ`).
- **Red-team critique:** Fails `t ≥ 2` and Bonferroni (`2.9`) at both caps on real data, fails `ex5` and Feb–Apr at Q60, and relies on live curve decoding + `net_hat_wf` (which needs ≥3–10 settled 180 MW days to calibrate). Keep it in `check.py` passive scoring (after fixing `check.py`'s `--our-cap` and day 1–3 fallback bugs), but do not deploy.
