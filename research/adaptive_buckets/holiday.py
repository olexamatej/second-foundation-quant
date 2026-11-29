"""Calendar / holidays arm of adaptive_buckets (agent C). Research only; writes out_holiday.txt.

Q1 holidays as a prediction input: residual r = y − b·S_pre (b walk-forward no-intercept OLS over day hours of
   D−61..D−2) on holidays vs matched controls; Lufy's HOLIDAY_LOAD_ADJUSTMENT translated into an Ŝ shift and scored
   on its 5 rules and on all holiday-like days.
Q2 holidays as a tilt: walk-forward per-hour (and per-block) mean residual of past holidays (≤ D−2), JS-shrunk to 0,
   Δq = c·m*, c ∈ {1, 2}; and "treat holiday as Sunday" in a trailing EWMA day-type residual shape.
Q3 bridge / day-after / Christmas–New-Year window: descriptive only.
Increments over lib.base_book, proxy k 0.0195 and 0.03.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402
from dateutil.easter import easter  # noqa: E402

OUT = Path(__file__).resolve().parent / "out_holiday.txt"
ERAS = ["hist", "r1", "r2", "r3"]
BETA_K = 0.025 / (2 * lib.K_REAL)  # MW of book per EUR/MWh of Ŝ (0.641)
# Bot load->Ŝ sensitivity: c_load·w/scale from strategy_v2rb.v2r.core_r.fitted(...)["base"] (extras on),
# computed offline: 23.52 EUR/MWh per GW on the 2024 fit, 22.44 on the final fit (2025+). Bot multiplies by MW/1000.
SENS = {"hist": 23.52, "r1": 22.44, "r2": 22.44, "r3": 22.44}
HOL_MW = -334.5436
BLOCKS = {"00-05": range(0, 6), "06-08": range(6, 9), "09-13": range(9, 14), "14-19": range(14, 20),
          "20-23": range(20, 24)}
lines: list[str] = []


def pr(s=""):
    print(s)
    lines.append(str(s))


def bot_rule(day: str) -> bool:
    d = dt.date.fromisoformat(day)
    e = easter(d.year)
    return d in (e - dt.timedelta(2), e + dt.timedelta(1), dt.date(d.year, 5, 1), e + dt.timedelta(40),
                 dt.date(d.year, 11, 17))


# ---------------- panel + residual ----------------
P = lib.load_panel()
P["blk"] = pd.cut(P.h, [-1, 5, 8, 13, 19, 23], labels=list(BLOCKS)).astype(str)
days = sorted(P.day.unique())
dts = pd.to_datetime(pd.Series(days, index=days))
D = P.groupby("day").agg(era=("era", "first"), dow=("dow", "first"), is_hol=("is_hol", "first"),
                         dtype=("dtype", "first"))
D["bot"] = [bot_rule(d) for d in D.index]
D["wkhol"] = D.is_hol & (D.dow < 5)

# walk-forward b: no-intercept OLS of y on S_pre, day hours, days in [D−61, D−2]
dayh = P[P.h >= 6]
sxy = (dayh.y * dayh.S_pre).groupby(dayh.day).sum().reindex(days)
sxx = (dayh.S_pre ** 2).groupby(dayh.day).sum().reindex(days)
cal = pd.date_range(dts.min(), dts.max())
sxy_c = pd.Series(sxy.values, index=dts.values).reindex(cal).fillna(0)
sxx_c = pd.Series(sxx.values, index=dts.values).reindex(cal).fillna(0)
b_c = (sxy_c.rolling(60, min_periods=20).sum().shift(2) / sxx_c.rolling(60, min_periods=20).sum().shift(2))
b = pd.Series(b_c.reindex(dts.values).values, index=days).fillna(1.0)
P["b"] = P.day.map(b)
P["r"] = P.y - P.b * P.S_pre
pr(f"walk-forward b (y on S_pre, 60 d, lag 2): median by era "
   + " ".join(f"{e} {b[D.era == e].median():.2f}" for e in ERAS))

R = P.pivot_table(index="day", columns="h", values="r")
Y = P.pivot_table(index="day", columns="h", values="y")
S = P.pivot_table(index="day", columns="h", values="S_pre")


def blockmeans(M: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({k: M[list(v)].mean(axis=1) for k, v in BLOCKS.items()})
    out["day06-23"] = M[list(range(6, 24))].mean(axis=1)
    return out


RB, YB, SB = blockmeans(R), blockmeans(Y), blockmeans(S)


def tt(x):
    x = pd.Series(x).dropna()
    return (x.mean(), lib.tstat(x), len(x))


# bridge / day-after / xmas window flags (workday, not holiday)
hol_set = set(D.index[D.is_hol])


def shifted(d, k):
    return (dt.date.fromisoformat(d) + dt.timedelta(k)).isoformat()


D["bridge"] = [(not D.is_hol[d]) and D.dow[d] < 5 and (
    (D.dow[d] == 4 and shifted(d, -1) in hol_set) or (D.dow[d] == 0 and shifted(d, 1) in hol_set))
    for d in D.index]
D["after"] = [(not D.is_hol[d]) and D.dow[d] < 5 and shifted(d, -1) in hol_set and not D.bridge[d] for d in D.index]
D["xmaswin"] = [(not D.is_hol[d]) and D.dow[d] < 5 and (d[5:] >= "12-27" or d[5:] <= "01-02") for d in D.index]
special = D.is_hol | D.bridge | D.after | D.xmaswin


def matched(d, kind):
    t0 = pd.Timestamp(d)
    c = D[(~special) & (D.era == D.era[d])]
    cd = pd.to_datetime(c.index)
    near = np.abs((cd - t0).days) <= 21
    if kind == "sun":
        return list(c.index[near & (c.dow == 6).values])
    return list(c.index[near & (c.dow == D.dow[d]).values])


def diff_table(flag: str, label: str, kinds=("wd", "sun")):
    pr(f"\n## {label}: day-level (affected day minus mean of matched controls ±21 d, same era), EUR/MWh: "
       "mean (t, n)")
    for kind in kinds:
        pr(f"  vs {'same-weekday workdays' if kind == 'wd' else 'Sundays'}")
        hdr = "    {:10s}".format("") + "".join(f"{e:>22s}" for e in ERAS)
        pr(hdr)
        rows = {}
        for e in ERAS:
            dd = D.index[D[flag] & (D.era == e)]
            for nm, M in [("resid r", RB), ("y", YB), ("S_pre", SB)]:
                for col in M.columns:
                    vals = []
                    for d in dd:
                        m = matched(d, kind)
                        if m and d in M.index:
                            vals.append(M.loc[d, col] - M.loc[m, col].mean())
                    rows.setdefault((nm, col), {})[e] = tt(vals)
        for (nm, col), v in rows.items():
            if nm != "resid r" and col != "day06-23":
                continue
            pr(f"    {nm + ' ' + col:18s}" + "".join(
                f"   {v[e][0]:+7.2f} ({v[e][1]:+5.2f},{v[e][2]:3d})" if v[e][2] else f"{'-':>22s}" for e in ERAS))


pr("\n# Q1. Holidays vs the Ŝ forecast (residual r = y − b·S_pre)")
pr("Holiday set: CZ national ∪ DE nationwide (build.holidays). wkhol = holiday on Mon–Fri (weekend ones are already "
   "Sat/Sun). Controls exclude holidays, bridges, day-after and Xmas window.")
pr("Rows 'y day06-23' and 'S_pre day06-23': if Ŝ already captures the holiday, the y difference ≈ b·(S difference) and "
   "the residual difference ≈ 0.")
diff_table("wkhol", "weekday holidays")
diff_table("bot", "Lufy's 5 rules (GF, EM, 5-1, Ascension+1 Fri, 11-17)", kinds=("wd",))

# ---------------- scoring helpers ----------------
q0 = lib.base_book(P)
day_mask = (P.h >= 6).to_numpy()


def incr(tilt, k):
    q1 = lib.base_book(P, tilt=tilt)
    return lib.daily(P, lib.proxy_pnl(P, q1, k) - lib.proxy_pnl(P, q0, k))


def report(name, tilt, aff_days):
    aff = pd.Index(sorted(aff_days))
    res = {}
    for k in (0.0195, 0.03):
        inc = incr(tilt, k)
        parts = []
        for e in ERAS:
            ie = inc[D.era.reindex(inc.index) == e]
            a = ie.reindex(aff.intersection(ie.index)).dropna()
            ex5 = a.drop(a.nlargest(5).index).sum() if len(a) > 5 else np.nan
            res[(k, e)] = (a.mean() if len(a) else np.nan, lib.tstat(a), len(a), ie.mean(), ex5)
            parts.append(f"{res[(k, e)][0]:+7.0f} t{res[(k, e)][1]:+5.2f} n{len(a):2d} /all{ie.mean():+5.0f}"
                         + (f" ex5Σ{ex5:+7.0f}" if len(a) > 5 else " ex5Σ    n/a"))
        th, t3 = res[(k, "hist")][1], res[(k, "r3")][1]
        z = (th + t3) / np.sqrt(2) if np.isfinite(t3) else np.nan
        tierA = th >= 2 and (res[(k, "r3")][0] >= 0 if np.isfinite(res[(k, "r3")][0]) else False) and \
            (res[(k, "hist")][4] > 0)
        tierB = np.sign(res[(k, "hist")][0]) == np.sign(res[(k, "r3")][0]) and z >= 2
        pr(f"  {name:28s} k{k:<6} | " + " | ".join(parts) + f" | zB {z:+5.2f} A:{'Y' if tierA else 'n'} "
           f"B:{'Y' if tierB else 'n'}")
    return res


HDR = ("  {:28s} {:8s} | ".format("candidate", "") + " | ".join(f"{e}: EUR/aff-day t n /all-days ex-top5 sum"
                                                                 for e in ERAS))

# ---------------- Q1b: Lufy's load shift ----------------
pr("\n# Q1b. HOLIDAY_LOAD_ADJUSTMENT as Ŝ shift: ΔŜ = −0.3345 GW × sens (hist 23.5, else 22.4 EUR/MWh/GW) "
   "≈ −7.5..−7.9 EUR/MWh, Δq = 0.641·ΔŜ ≈ −4.8..−5.0 MW on hours 06–23 (proxy book; night trades jump only)")
pr("NB the 5 dates were chosen on load outcomes (2026 dates), and the rule includes Fri after Ascension (a bridge "
   "day), not Ascension itself.")
pr(HDR)
era_arr = P.era.to_numpy()
dS = np.array([HOL_MW / 1000 * SENS[e] for e in era_arr])
sets = {"bot 5 rules": D.index[D.bot], "all weekday holidays": D.index[D.wkhol],
        "all holidays (incl. weekend)": D.index[D.is_hol],
        "wkhol ∪ bot (bridge Fri)": D.index[D.wkhol | D.bot]}
for nm, dd in sets.items():
    m = P.day.isin(set(dd)).to_numpy() & day_mask
    report(nm, np.where(m, BETA_K * dS, 0.0), dd)
pr("  Same sets with 2× and −1× the shift (sign / magnitude check):")
for mult in (2.0, -1.0):
    for nm in ("bot 5 rules", "all weekday holidays"):
        dd = sets[nm]
        m = P.day.isin(set(dd)).to_numpy() & day_mask
        report(f"{nm} x{mult:+g}", np.where(m, mult * BETA_K * dS, 0.0), dd)
# list the bot-rule days
pr("  bot-rule days in panel (k 0.0195 increment EUR, residual day06-23 mean):")
inc_b = incr(np.where(P.day.isin(set(sets["bot 5 rules"])).to_numpy() & day_mask, BETA_K * dS, 0.0), 0.0195)
for d in sets["bot 5 rules"]:
    pr(f"    {d} {D.era[d]:4s} dow{D.dow[d]} incr {inc_b.get(d, np.nan):+7.0f}  r̄ {RB.loc[d, 'day06-23']:+7.2f}")
SEL = {"2026-04-03", "2026-04-06", "2026-05-01", "2026-05-15", "2026-11-17"}
pr("  Pooled over all eras (k 0.0195), EUR/affected day (t, n):")
for nm, dd in [("bot 5 rules, all", sets["bot 5 rules"]),
               ("bot 5 rules, outside the 5 selection dates", [d for d in sets["bot 5 rules"] if d not in SEL]),
               ("bot 5 rules, the 5 selection dates (in-sample)", [d for d in sets["bot 5 rules"] if d in SEL]),
               ("all weekday holidays", sets["all weekday holidays"]),
               ("all holidays", sets["all holidays (incl. weekend)"])]:
    inc = incr(np.where(P.day.isin(set(dd)).to_numpy() & day_mask, BETA_K * dS, 0.0), 0.0195).reindex(dd)
    pr(f"    {nm:48s} {inc.mean():+7.0f} (t {lib.tstat(inc):+5.2f}, n {len(inc)}), ex-top-5 sum "
       f"{inc.drop(inc.nlargest(5).index).sum():+7.0f}")

# ---------------- Q2: walk-forward holiday tilt ----------------
pr("\n# Q2a. Walk-forward holiday tilt: m_h = mean residual of past holidays (delivery ≤ D−2, all prior eras pooled), "
   "JS-shrunk to 0 (τ² across buckets − mean σ²/n, floor 0), Δq = c·m*, all 24 h, applied on holiday days")
pr(HDR)
hol_days_sorted = [d for d in days if D.is_hol[d]]


def wf_tilt(apply_flag: str, est_flag: str, bucket: str):
    """Per-row tilt (EUR, before c) on days with apply_flag, estimated from past est_flag days ≤ D−2."""
    out = np.zeros(len(P))
    est_days = [d for d in days if D[est_flag][d]]
    shrink_log = []
    for d in days:
        if not D[apply_flag][d]:
            continue
        past = [x for x in est_days if x <= shifted(d, -2)]
        if len(past) < 4:
            continue
        Rp = R.loc[past]
        if bucket == "H":
            cols = {h: [h] for h in range(24)}
        else:
            cols = {k: list(v) for k, v in BLOCKS.items()}
        m = {}
        v = {}
        for k, hs in cols.items():
            x = Rp[hs].mean(axis=1).dropna()
            m[k], v[k] = x.mean(), x.var(ddof=1) / len(x)
        mm = np.array(list(m.values()))
        vv = np.array(list(v.values()))
        # shrink toward 0: use second moment around 0 (target is 0, not the cross-bucket mean)
        tau2 = max(0.0, (mm ** 2).mean() - vv.mean())
        f = tau2 / (tau2 + vv) if tau2 > 0 else np.zeros_like(vv)
        ms = dict(zip(m.keys(), mm * f))
        shrink_log.append(f.mean())
        idx = np.where((P.day == d).to_numpy())[0]
        for i in idx:
            h = P.h.iat[i]
            out[i] = ms[h] if bucket == "H" else ms[P.blk.iat[i]]
    return out, (np.mean(shrink_log) if shrink_log else np.nan)


for apply_flag, est_flag, lab in [("is_hol", "is_hol", "all hol"), ("wkhol", "wkhol", "wk hol")]:
    for bucket in ("H", "B"):
        base_t, fbar = wf_tilt(apply_flag, est_flag, bucket)
        aff = D.index[D[apply_flag]]
        for c in (1.0, 2.0):
            report(f"{lab} {bucket} c{c:g} (shr {fbar:.2f})", c * base_t, aff)

# ---------------- Q2b: treat holiday as Sunday in a trailing day-type shape ----------------
pr("\n# Q2b. 'Holiday = Sunday' in a trailing day-type residual EWMA (HL 14/28 d, per dtype × hour, lag ≥ 2).")
pr("  Increment on weekday holidays only: Δq = c·(m̂[Sun-class,h] − m̂[workday,h]) i.e. switching the label from "
   "workday to Sunday; 'level' uses the residual EWMA, 'shape' demeans each class's 24-h profile.")
pr(HDR)
dtype_wd = D.dow.map(lambda w: 0 if w < 5 else (1 if w == 5 else 2))  # weekday label ignoring holidays
Rv = R.reindex(days)
dd_num = (dts - dts.min()).dt.days.to_numpy()


def ewma_class(cls_of_day: pd.Series, HL: float, apply_days, demean: bool):
    """For each day in apply_days: EWMA (HL days) of residual by class and hour over days ≤ D−2."""
    M = Rv.sub(Rv.mean(axis=1), axis=0) if demean else Rv
    arr = M.to_numpy()
    cls = cls_of_day.reindex(days).to_numpy()
    res = {}
    for d in apply_days:
        i = days.index(d)
        t0 = dd_num[i]
        okp = dd_num <= t0 - 2
        w = 0.5 ** ((t0 - dd_num) / HL)
        est = {}
        for c in (0, 2):
            sel = okp & (cls == c) & np.isfinite(arr).all(axis=1)
            if sel.sum() < 3:
                est[c] = np.full(24, np.nan)
                continue
            ww = w[sel]
            est[c] = (arr[sel] * ww[:, None]).sum(0) / ww.sum()
        res[d] = est[2] - est[0]
    return res


for HL in (14, 28):
    for demean in (False, True):
        aff = list(D.index[D.wkhol])
        # Sunday class estimated with holidays in it (panel dtype), workday class without holidays
        est = ewma_class(D.dtype.astype(int), HL, aff, demean)
        base_t = np.zeros(len(P))
        for d, v in est.items():
            idx = np.where((P.day == d).to_numpy())[0]
            base_t[idx] = np.nan_to_num(v[P.h.to_numpy()[idx]])
        for c in (1.0, 2.0):
            report(f"hol=Sun HL{HL} {'shape' if demean else 'level'} c{c:g}", c * base_t, aff)

# ---------------- Q3: bridge / after / xmas window (descriptive) ----------------
pr("\n# Q3. Descriptive only (tiny n): bridge days, workday after a holiday, Xmas–NY window (12-27..01-02 workdays)")
pr("  counts per era: " + " ".join(f"{e}: bridge {int((D.bridge & (D.era == e)).sum())} after "
                                   f"{int((D.after & (D.era == e)).sum())} xmas {int((D.xmaswin & (D.era == e)).sum())}"
                                   for e in ERAS))
for flag, lab in (("bridge", "bridge days"), ("after", "day after holiday"), ("xmaswin", "Xmas–NY window")):
    diff_table(flag, lab, kinds=("wd",))
pr("  bridge days list: " + ", ".join(f"{d}({D.era[d]})" for d in D.index[D.bridge]))

pr("""
# Summary (written after the run; numbers above are the evidence)
- Sign: weekday holidays have y below b·Ŝ vs same-weekday workdays in hist (−9.8), r2 (−14.4), r3 (−33.1 EUR/MWh,
  n 5); r1 +1.4 (n 7). No era is significant (|t| ≤ 1.1). Ŝ_pre barely moves on holidays (−7.3 hist, +2.3 r2, +4.7 r3)
  while y falls, so Ŝ does not fully price the holiday drop. Vs Sundays, holidays sit even lower (hist −17.5, t −2.1).
- The bot shift is ΔŜ ≈ −7.5 EUR/MWh (−334.5 MW × 22.4 EUR/MWh/GW), only about −4.8 MW of book on 06–23.
- Lufy's 5 rules: +717/aff-day pooled (t 1.12, n 18), but only +283 (t 0.37, n 13) outside the 5 selection dates;
  r3 (Easter 2027): 2 days, both negative (−1749, −2387). Neither tier can pass at n 2 in r3.
- The same shift on ALL holidays does better: hist +1542/aff-day t 2.32 (ex-top-5 sum +7.7k), pooled t 2.24, n 59.
  But r3 is −183 (t −0.10, n 6), so Tier A fails ('r3 not worse'), and Tier B fails (z 1.57). On weekday holidays
  only: hist t 1.93, every era positive, z 1.57, no pass.
- Walk-forward holiday tilt (Q2a) and 'holiday = Sunday' (Q2b): no pass; most variants negative in r2, ex-top-5 < 0.
- Q3 descriptive: bridge days and the Xmas–NY window flip sign between eras (r2 bridge +43, r1 −50; Xmas r2 +35,
  r3 −61) at n 3–6. Not a rule.
""")
OUT.write_text("\n".join(lines) + "\n")
