"""Paired same-day test of the v2r lag-1 overlay: arm − live(ON), live 2025-01..latest proxy + 2023-24 archive engine.

Live proxy (sf60_refit/vs_live.py sizing): q = sgn·min(60, |Ŝ'|/0.039), pnl = q·spread − 0.02q², complete days only.
Ŝ' = Ŝ_arm + v2rb drift shift on the arm's OWN Ŝ history (K 0.5, hl 10, min 5, cap 15; = the VM's lag-free store for
OFF) + thermal_merit adjustment (the live -thermal-nuc term). ON = Ŝ_v2r (live), OFF = Ŝ_v2 (overlay zeroed incl. γ0),
HALF = Ŝ_v2 + 0.5·overlay. The proxy sizes off |Ŝ'| only, so the v2rs split / H13 limit offsets do not enter it.
Archive: /tmp/sfrefit2/r3_arch_daily.parquet from arch_eval.py (engine re-clear, v2rs+H13 ladder, 60 MW).
t = paired daily t of Δ; ex5 = Δ without the 5 best Δ days; z = (t_hist + t_live)/√2."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sf60_refit2"))
from bot import _v2rb_core as cb
import livedata as ld

sp = ld.live_spreads().set_index("delivery_utc").spread
spdf = sp.rename("spread").rename_axis("delivery_utc").reset_index()
X = pd.read_parquet("/tmp/sfrefit2/r3_arms.parquet")


def shifted(S):
    sh = {d: (cb.shift(spdf, S, d, 0.5, 10.0, 5, 15.0) or 0.0) for d in sorted(S.index.floor("D").unique())}
    return S + S.index.floor("D").map(sh).to_numpy()


ix = X.index.intersection(sp.index)
full = ix.floor("D").value_counts(); ix = ix[ix.floor("D").isin(full[full == 24].index)].sort_values()


def pnl(S):
    S = S.reindex(ix).to_numpy(); q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039)
    return pd.Series(q * sp[ix].to_numpy() - 0.02 * q * q, index=ix).groupby(ix.floor("D")).sum()


RAW = {"on": X.on, "off": X.off, "half": (X.on + X.off) / 2}
SH = {k: shifted(v) + X.th for k, v in RAW.items()}
LIVE = {k: pnl(v) for k, v in SH.items()}
LIVE_ND = {k: pnl(v + X.th) for k, v in RAW.items()}   # no drift: isolates the overlay from the drift store
H = pd.read_parquet("/tmp/sfrefit2/r3_arch_daily.parquet")
HP = {k: H[k] for k in ("on", "off", "half")}
HND = {k.replace("_nd", ""): H[k] for k in ("on_nd", "off_nd", "half_nd")}


def st(d):
    d = d.dropna(); n = len(d)
    t = d.mean() / (d.std() / np.sqrt(n)) if n > 2 and d.std() > 0 else np.nan
    return n, d.sum() / 1e3, d.mean(), t, d.sort_values().iloc[:-5].sum() / 1e3 if n > 5 else np.nan


def rows(lab, P, arm, wins):
    out = []
    for w, sel in wins.items():
        d = P[arm] - P["on"]; d = d[sel(d.index)]
        n, tot, m, t, ex5 = st(d)
        wd, we = d[d.index.day_of_week < 5], d[d.index.day_of_week >= 5]
        out.append({"set": lab, "arm": arm, "win": w, "n": n, "ON k/d": P["on"][sel(P["on"].index)].mean() / 1e3,
                    "Δ k": tot, "Δ €/d": m, "t": t, "ex5 k": ex5, "wkday €/d": wd.mean(), "wkday t": st(wd)[3],
                    "wkend €/d": we.mean(), "wkend t": st(we)[3]})
    return out


def ts(a): return pd.Timestamp(a, tz="UTC")
LW = {"all live": lambda i: i >= ts("2025-01-01"),
      "25-01..03": lambda i: (i >= ts("2025-01-01")) & (i < ts("2025-04-01")),
      "25-04..07-30": lambda i: (i >= ts("2025-04-01")) & (i < ts("2025-07-31")),
      "25-07-31..10-31": lambda i: (i >= ts("2025-07-31")) & (i < ts("2025-11-01")),
      "25-11-01..latest": lambda i: i >= ts("2025-11-01"),
      "10-09..10-27 (VM nolag1)": lambda i: (i >= ts("2025-10-09")) & (i <= ts("2025-10-27"))}
HW = {"550 d": lambda i: i == i, "2023H2": lambda i: i < ts("2024-01-01"),
      "2024H1": lambda i: (i >= ts("2024-01-01")) & (i < ts("2024-07-01")), "2024H2": lambda i: i >= ts("2024-07-01")}

pd.set_option("display.width", 260); pd.set_option("display.max_columns", 30)
print("live days", ix.floor("D").nunique(), ix.min().date(), "..", ix.max().date(), "| thermal nonzero h", int((X.th.reindex(ix) != 0).sum()))
print("Ŝ' corr with spread (live, +drift+thermal): ON %.4f OFF %.4f HALF %.4f" % tuple(np.corrcoef(v.reindex(ix), sp[ix])[0, 1] for v in SH.values()))
print("Ŝ' sign hit (live): ON %.4f OFF %.4f HALF %.4f" % tuple((np.sign(v.reindex(ix)) == np.sign(sp[ix])).mean() for v in SH.values()))
print("overlay (ON−OFF) live: mean %.2f sd %.2f; corr(overlay, spread − Ŝ_v2) %.4f" % (
    (X.on - X.off)[ix].mean(), (X.on - X.off)[ix].std(), np.corrcoef((X.on - X.off)[ix], sp[ix] - X.off[ix])[0, 1]))
print("archive totals k:", (H.sum() / 1e3).round(1).to_dict(), "(rec = leaders60 base 7.89M reproduction)")
R = []
for arm in ("off", "half"):
    R += rows("LIVE proxy +drift+thermal", LIVE, arm, LW) + rows("LIVE proxy no drift", LIVE_ND, arm, LW)
    R += rows("HIST engine +drift H13", HP, arm, HW) + rows("HIST engine no drift", HND, arm, HW)
T = pd.DataFrame(R)
T.to_csv(Path(__file__).with_name("table.csv"), index=False)
print("\nΔ = arm − ON (current live book). Negative Δ = turning lag1 off / to half LOSES money.")
for s in T.set.unique():
    print(f"\n[{s}]"); print(T[T.set == s].drop(columns="set").round(2).to_string(index=False))

print("\nTier check, arm vs ON (main sets: LIVE +drift+thermal, HIST +drift H13):")
for arm in ("off", "half"):
    l = T[(T.set == "LIVE proxy +drift+thermal") & (T.arm == arm)].set_index("win")
    h = T[(T.set == "HIST engine +drift H13") & (T.arm == arm)].set_index("win")
    th, tl = h.loc["550 d", "t"], l.loc["all live", "t"]
    z = (th + tl) / np.sqrt(2)
    tierA = th >= 2 and l.loc["all live", "Δ k"] >= 0 and h.loc["550 d", "ex5 k"] > 0
    worst = l.loc[[w for w in LW if w.startswith("25-")], "Δ €/d"].min()
    tierB = np.sign(th) == np.sign(tl) and z >= 2 and worst > -2000
    print(f"  {arm} vs ON: t_hist {th:.2f} t_live {tl:.2f} z {z:.2f} | Tier A {tierA} | Tier B {tierB} | worst live window {worst:.0f} €/d")
    e = H["on"] - H[arm]; el = LIVE["on"] - LIVE[arm]
    print(f"     reverse (keep ON over {arm}): z {-z:.2f}, ex5 hist {e.sort_values().iloc[:-5].sum() / 1e3:.1f} k, ex5 live {el.sort_values().iloc[:-5].sum() / 1e3:.1f} k")
