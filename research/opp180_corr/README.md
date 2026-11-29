# opp180_corr: cross-team structure at 180 MW, the field's implied position, and the crowd tax

Research only: GET requests only, no game API calls, `bot/` untouched, no live change proposed. Any order-writing
change would need the user's explicit OK.

**Data cutoff.** The krejzac mirror (refreshed 2026-11-29 04:13 UTC) covers all 218 r3 days, 2026-11-23..**2027-06-28**,
all `complete`. The VM `rounds/r3/analysis` gate forecasts were fetched by month for 2026-11-23..2027-06-30 (`fetch_fc.py`
writes `data/opp180_corr/fc_r3.parquet`, which git ignores). The 60 MW era (2025-07-31..2026-11-22, 452 days) is "hist".

Scripts are run as `.venv/bin/python -I research/opp180_corr/<x>.py`:

| script | question | output |
|---|---|---|
| `corr.py` | correlation and clusters, lead-lag, twins, EUR/day by month | `out_corr.txt` |
| `profile.py` | implied positions per team and for the field | `out_profile.txt` |
| `regime.py` | why teams stopped working after April | `out_regime.txt` |
| `components.py` | is the field's loss forecast error or crowd residual? | `out_components.txt` |
| `crowdtax.py` | field net by block x month, and fade candidates | `out_crowdtax.txt` |

**Method.** Team day PnL is exactly Σ_h q_h·s_h (lead180_reverse). Regressing day PnL on X_dk = Σ_h f_k(d,h)·s_dh
gives β_k, the MW held per unit of each gate-legal feature:
- 5 block constants: night 0-5, morn 6-9, solar 10-15, eve 16-20, late 21-23 UTC;
- `shape14`: the trailing 14-day hour shape ending D-2;
- `mom7`: the trailing 7-day level ending D-2;
- `fcdev`: the forecasters' equal-weight mean minus the DA view, as implied spread (= fund_deveq);
- `wind_lvl`.

The FIELD is the sum of the 20 other teams. Its net position by block is identified only at month or period
resolution. The decoded DA curves stop at 2027-04-04, so nothing hourly is available for May-Jun.

## 1. Correlation structure (out_corr.txt)

- **The field is one big directional bet.** Field PnL excluding us, in k EUR/day: Nov −545, Dec +93, Jan −93, Feb −47,
  Mar −28, Apr −27, **May −222, Jun +211**. The field total over r3 is −8.3M.
- **Clusters** (average linkage, r ≥ 0.5):
  - r3 overall: {Els, aLLMighty, fritezovane, Gaians} r .57; {Mixstars, Lambda} .52; {Shift Happens, us} .56.
  - May-Jun: **{Mixstars, Gaians, Lambda, Optimize} r .65**; {Els, Pastikari} .67; {fritezovane, aLLMighty} .63;
    {gex, U235} .54.
- **Migrations.**
  - Gaians left the Els cluster (DJF and MA) for the Mixstars cluster (MJ: corr .69 with Mixstars).
  - Pastikari went from our cluster (MA: .58 with us) to Els (MJ: .67).
  - **We left every cluster.** Our May-Jun corr with the field is −0.03, against .80 in DJF and .67 in MA. Our corr with
    Mixstars is −0.37 and with Gaians −0.22. We are now the most independent book among the leaders.
- **Who copies whom.** There are no exact PnL twins in r3: only 3 days, Pastikari and nahé, all in DJF. So nobody
  runs the same code. Lead-lag on PnL is weak: the largest is Mixstars→aLLMighty at lag-1 corr .24 against a null SD of
  .07, and Mixstars leads 5 of the top 10 pairs. Spread autocorrelation partly explains this, so it is not proof of
  copying. The shared driver is common inputs, not copying: see 2.

## 2. What the field holds (out_profile.txt, out_crowdtax.txt)

- **The common factor is fcdev**, i.e. trading the forecasters' consensus against the DA blend:
  - Mixstars t 13.5, Pastikari 8.0, Els 6.4, Gaians 6.1, Meow 3.5. **Our loading is 3 (t 1.9).**
  - Field loading on fcdev: +450 MW per 10 EUR in DJF, +197 in MA, +141 in MJ (t 7.5 / 4.4 / 2.6). The field also goes
    short as wind rises: −100..−180 MW per GW, t −3.
- **Field net by block (month OLS, MW).** The field moved from net long (Nov-Dec: solar +1.2..2.4 GW, eve +1.4..2.1 GW)
  to **net short everywhere in May** (night −718, morn −215, solar −997, eve −658, late −383) and short except solar and
  late in June. The krejzac implied level agrees in sign: +373 in Nov, ≈ −85 MW in May-Jun.
- **Return of each pure style feature by month** (EUR/day per unit):
  - fcdev: Mar +587, Apr +48, **May −258**, Jun +357.
  - shape14: **May +230**, Jun −31.
  - mom7: May +376, Jun −78.

## 3. Why Gaians, Shift, Pastikari and gex stopped working (out_regime.txt)

| team | Mar-Apr | May-Jun | what changed |
|---|---|---|---|
| **Gaians** | +4.0k/d | −0.2k/d | May −11.2k, Jun +11.8k. It became a Mixstars clone, net short every block (−17..−33 MW) plus fcdev (+14, t 6.1). In May the fcdev leg cost −3.5k/d and the solar short −3.5k/d. It is not broken, just in the same crowded bet as the field. |
| **Shift Happens** | +5.1k/d | −0.7k/d | Momentum style: shape14 +21 (t 2.8) and mom7 +10. Shape momentum paid in May (+4.8k/d) and reversed in June (shape14 −31, mom7 −78), so June was −7.0k/d. |
| **Pastikari** | +7.2k/d | −2.5k/d | Pure fcdev player (+21, t 8). fcdev −258 in May → −5.5k/d. It recovered in June on the fit (+7.3) but realised only +0.4. |
| **gex** | +7.7k/d | −16.8k/d | Style drift: morning long 52→121 MW, solar short −25→−101, late long −62→+133, shape14 7→47 (t 4.7). In June, morning spread −18.7 and late −15.3 → −29.5k/d actual. Most of it is unexplained (fit −5.4), i.e. large hourly bets that went wrong. |

The leaders that survived (Els, Meow, Optimize) carry the same fcdev loading at larger size, so June repaid them
(Els +43k/d, Optimize +81k/d). **May-Jun is one factor, fcdev, which failed in May and paid in June,** plus a short
bias across the field.

## 4. Where the field is collectively wrong (out_components.txt, out_crowdtax.txt)

Field EUR attributed to each block (β·X, k EUR/day):
- solar: Nov **−342**, Mar −36, **May −198**;
- eve: Nov −173.

The field takes the wrong side of the solar block at regime turns:
- Nov: long 2.4 GW, solar spread −23.5.
- May: short 1.0 GW, solar spread +33.0.

Decomposition of the May solar +33: **solar forecast error +21.3**, thermal +11.7, **residual +10.2**. So the field
lost mainly because the DA solar view was too high, not mainly through its own impact.

**Crowd-residual regime.**
- Nov-Dec: residual −10..−29 in every block, while the field was long (overbuy).
- Feb-Jun: residual +3..+16 in almost every block, while the field is net short.
- Across 40 block-months, corr(field net, residual) is −0.35.

This is the crowd tax: the side the field crowds onto gets a worse DA price. It is the same mechanism dayside3
measured hourly (κ ≈ 3.6 EUR/MWh per 100 MW). The thermal component is +5..+16 in every block-month, a structural term
the field does not fade either.

## 5. Gate-legal exploits tested

All are increments over our actual book: krejzac `our_net_mwh`, scaled ×3 in the 60 MW era. Own impact is removed, and
the clip is ±180. Numbers are for K 0.0195; K 0.03 gives the same verdicts.

| candidate | hist60 €/d (t) | r3 €/d (t) | r3 MJ €/d (t) | zB | verdict |
|---|---|---|---|---|---|
| fade field block net, W28 OLS to D-2, 0.02 MW/MW | −2 (−0.01) | +1232 (1.70) | −451 (−0.41) | 1.20 | FAIL |
| same at 0.05 | −187 (−0.26) | +2628 (1.46) | −1478 | 0.85 | FAIL |
| same W56, 0.02 | −112 (−0.46) | +434 (0.83) | +52 | 0.27 | FAIL |
| fade the solar block only, W28, 0.05 | −364 (−0.98) | +2007 (1.47) | −541 | 0.35 | FAIL |
| fade the field implied level, lag 2, 0.02 | +3 (0.02) | +228 (0.42) | +197 | 0.31 | FAIL |
| **trailing 14d residual level (D-2), 1 MW/EUR all day** | −27 (−0.09) | **+1465 (1.85)** | **+2255 (1.76)** | 1.24 (1.57 at K .03) | FAIL Tier A/B; r3-only, ex5 MJ only +10k |

**Conclusion.** The crowd tax is real in r3: residual +8 EUR/MWh while the field is net short. It is not harvestable
on top of our book in any way that also holds in the 60 MW era. Fading the field's estimated blocks adds +1.2k/d in r3
DJF-Apr but loses in May-Jun.

Our live shape tilt already collected the May solar mispricing: shape14 earned us +4.9k/d in May (regime.py
attribution). That is why we are +6.0k/d in May while the field lost −222k/d. The remaining exposure is that the shape
tilt and momentum both reversed in June (shape14 −31). We stayed positive (+3.4k/d) because our fcdev loading is near
zero, while Shift and gex lost on that reversal.

**Monitor (not a proposal).** Pre-register the residual-level tilt at 1 MW/EUR as a paper arm. It needs hist t ≥ 2 or
zB ≥ 2 on fresh days before any proposal, and any live change needs the user's explicit OK.
