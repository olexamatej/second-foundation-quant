"""V: adversarial check of β=0.10 conviction sizing WITH the HB14 anchor.

Frame: research/deep_audit/r3_OOS/out/hours_base.pkl (read-only), common.py from r3_N3 pointed at r3_OOS/out.
HB14 shift = h14[hour] − g7 (research/sf_r8_hf common.biases, restored from git 1a93120^ into ./hb14_src),
applied only on hours whose inferred anchor d matches D̂ + g7 within 1 € (as sf_r8_hf/reclear.py).
Run: .venv/bin/python -I research/deep_audit/r4_V/verify_beta.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/deep_audit/r3_N3"))
import common  # noqa: E402

sys.path.insert(0, str(HERE / "hb14_src"))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("hbc", HERE / "hb14_src/common.py")
hbc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hbc)

from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402

common.NH = ROOT / "research/deep_audit/r3_OOS/out"
OUT = Path("/tmp/r4_V")
OUT.mkdir(exist_ok=True)
LO, HI = common.LO, common.HI
K = v2.K_REAL
assert rs.FRAC == 0.5 and rs.OFF == 20.0 and rs.WEAK_OFF == 10.0, (rs.FRAC, rs.OFF, rs.WEAK_OFF)

recs, H, _ = common.load_data()
H["exact"] = False
chk = pd.read_csv(common.NH / "check_rebuild.csv")
ci = pd.to_datetime(chk.day).dt.tz_localize("UTC") + pd.to_timedelta(chk.hour, "h")
ex = chk.same_side & (chk.max_px_err < 0.02) & (chk.mw_err < 0.01)
H["exact"] = pd.Series(ex.to_numpy(), index=ci).reindex(H.index).fillna(False).to_numpy()

# --- HB14 shifts -------------------------------------------------------------------------------------------
da = {}
for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
    for m in json.load(open(f))["market"]:
        if m.get("day_ahead_price_eur_mwh") is not None:
            da[pd.Timestamp(m["delivery_start"]).tz_convert("UTC")] = float(m["day_ahead_price_eur_mwh"])
da = pd.Series(da).sort_index()
dh = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
dh["t"] = pd.to_datetime(dh.delivery_utc, utc=True)
dh = dh.drop_duplicates("t", keep="last").set_index("t").d_hat
res = (da - dh.reindex(da.index)).dropna()
days = sorted(H.day.unique())
BI = hbc.biases(res, days)
shift = np.zeros(len(recs))
used = np.zeros(len(recs), bool)
for j, r in enumerate(recs):
    B = BI[r["day"]]
    t = r["t"]
    dhat = dh.get(t, np.nan)
    if np.isfinite(dhat) and np.isfinite(B["g7"]) and abs(r["d"] - dhat - B["g7"]) < 1.0:
        used[j] = True
        h14 = B["h14"][r["hour"]]
        shift[j] = (h14 - B["g7"]) if np.isfinite(h14) else 0.0
H["hb_shift"] = shift
H["hb_used"] = used
s_all = H["s_final"].to_numpy()


def q_live(s, cap):
    return min(cap, abs(s) / (2 * K))


def q_beta(s, cap, beta=0.10):
    return min(cap, beta * abs(s) / (2 * K))


def split_book(s, d, q_px, q_vol):
    """v2rs 5+5 split; limits computed from q_px, volumes from q_vol (q_px == q_vol → exactly v2rs/beta_ladder)."""
    off = rs.WEAK_OFF if abs(s) < rs.WEAK_S else rs.OFF
    out = []
    for o in (off, 0.0):
        px = rs._tranches(s, d, q_px * 0.5, 5, LO, HI, o)
        if not px:
            continue
        m = len(px)
        vol = np.floor(q_vol * 0.5 / m * 1000) / 1000
        if vol <= 0:
            continue
        out += [(sd, p, float(vol)) for sd, p, _ in px]
    return out


def make(kind, cap, hb):
    def fn(j, r):
        s = float(s_all[j])
        if not np.isfinite(s) or s == 0.0:
            return []
        d = float(r["d"]) + (shift[j] if hb else 0.0)
        ql, qb = q_live(s, cap), q_beta(s, cap)
        if kind == "ladder":
            return rs.ladder(s, d, cap, 10, LO, HI)
        if kind == "beta":
            return split_book(s, d, qb, qb)
        if kind == "beta_vol_live_px":  # β volumes, live-ladder (Q-cap) limit prices
            return split_book(s, d, ql, qb)
        if kind == "live_vol_beta_px":  # live volumes, β limit prices
            return split_book(s, d, qb, ql)
        raise ValueError(kind)
    return fn


rs.WEAK_S = 13.0
# sanity: split_book(q,q) == rs.ladder at cap
for j in range(0, len(recs), 97):
    s = s_all[j]
    if np.isfinite(s) and s != 0:
        a = rs.ladder(s, recs[j]["d"], 60.0, 10, LO, HI)
        b = split_book(s, recs[j]["d"], q_live(s, 60), q_live(s, 60))
        assert a == b, (j, a, b)

ARMS = {
    "BASE_Q60_noHB": ("ladder", 60.0, False),
    "LIVE_Q60_HB14": ("ladder", 60.0, True),
    "Q180_HB14": ("ladder", 180.0, True),
    "B180_noHB": ("beta", 180.0, False),
    "B180_HB14": ("beta", 180.0, True),
    "B60_HB14": ("beta", 60.0, True),
    "B180vol_Q60px_HB14": ("beta_vol_live_px", 60.0, True),  # see note: px from Q60 ladder, vol from β cap 180
    "Q60vol_B180px_HB14": ("live_vol_beta_px", 60.0, True),
}
NV = {}
for name, (kind, cap, hb) in ARMS.items():
    if kind == "beta_vol_live_px":
        def fn(j, r, cap=cap):
            s = float(s_all[j])
            if not np.isfinite(s) or s == 0.0:
                return []
            d = float(r["d"]) + shift[j]
            return split_book(s, d, q_live(s, 60.0), q_beta(s, 180.0))
    elif kind == "live_vol_beta_px":
        def fn(j, r, cap=cap):
            s = float(s_all[j])
            if not np.isfinite(s) or s == 0.0:
                return []
            d = float(r["d"]) + shift[j]
            return split_book(s, d, q_beta(s, 180.0), q_live(s, 60.0))
    else:
        fn = make(kind, cap, hb)
    NV[name] = common.reclear_book(recs, fn)
    print("cleared", name, f"mean|MW| {np.abs(NV[name][0]).mean():.1f}", flush=True)

GAM = {"x1": 0.0, "x2 g.31": 0.31, "x3 g.42": 0.42, "x3lin g.62": 0.62}
P = {(a, g): pd.Series(common.pnl_hourly(H, *NV[a], k=0.0195, gamma=gv), index=H.index) for a in NV for g, gv in GAM.items()}
for a in NV:
    for k in (0.0087, 0.028):
        P[(a, f"k{k}")] = pd.Series(common.pnl_hourly(H, *NV[a], k=k, gamma=0.0), index=H.index)

WIN = {"IS 07-31..04-25": ("2025-07-31", "2026-04-25"), "HO 04-26..08-25": ("2026-04-26", "2026-08-25")}


def st(x: pd.Series):
    d = x.groupby(x.index.floor("D")).sum()
    mo = d.groupby(d.index.strftime("%Y-%m")).mean()
    return dict(n=len(d), mean=d.mean(), t=common.hac_t(d.to_numpy()), ex5=d.drop(d.nlargest(5).index).sum(),
                pos=(d > 0).mean(), worst=d.min(), p05=d.quantile(0.05),
                months="".join("+" if v > 0 else "-" for v in mo), mo=mo)


rows = []
lines = []
for wn, (a, b) in WIN.items():
    m = ((H.day >= a) & (H.day <= b)).to_numpy()
    lines.append(f"\n## {wn}: n_h {m.sum()}, HB used {H.hb_used[m].mean():.3f}, mean|shift| {np.abs(shift[m & used]).mean():.1f}")
    for base in ("BASE_Q60_noHB", "LIVE_Q60_HB14"):
        for g in GAM:
            sb = st(P[(base, g)][m])
            lines.append(f"  level {base:16s} {g:10s}: {sb['mean']:+8,.0f}/d t {sb['t']:+.2f} worst {sb['worst']/1e3:+.1f}k p05 {sb['p05']/1e3:+.1f}k")
    for arm in NV:
        for g in list(GAM) + ["k0.0087", "k0.028"]:
            for base in ("BASE_Q60_noHB", "LIVE_Q60_HB14"):
                if arm == base:
                    continue
                gb = g
                x = P[(arm, g)][m] - P[(base, gb)][m]
                s = st(x)
                lv = st(P[(arm, g)][m])
                rows.append(dict(win=wn, arm=arm, base=base, world=g, **{k: v for k, v in s.items() if k != "mo"},
                                 lvl_worst=lv["worst"], lvl_p05=lv["p05"], lvl_mean=lv["mean"],
                                 mw=np.abs(NV[arm][0][m]).mean(),
                                 mo=" ".join(f"{k[2:]}:{v:+.0f}" for k, v in s["mo"].items())))
R = pd.DataFrame(rows)
R.to_csv(OUT / "verify_beta.csv", index=False)
print("\n".join(lines))
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 120)
for wn in WIN:
    print(f"\n=== {wn} ===")
    sub = R[R.win == wn]
    print(sub[["arm", "base", "world", "mean", "t", "ex5", "pos", "worst", "p05", "lvl_worst", "lvl_p05", "mw", "months"]]
          .round({"mean": 0, "t": 2, "ex5": 0, "pos": 2, "worst": 0, "p05": 0, "lvl_worst": 0, "lvl_p05": 0, "mw": 1}).to_string(index=False))
    print(sub[(sub.world == "x1")][["arm", "base", "mo"]].to_string(index=False))

# block × side attribution of B180_HB14 − LIVE_Q60_HB14 on holdout, and by |Ŝ| bucket
m = ((H.day >= "2026-04-26") & (H.day <= "2026-08-25")).to_numpy()
dd = (P[("B180_HB14", "x1")] - P[("LIVE_Q60_HB14", "x1")])[m]
Hm = H[m]
nd = Hm.day.nunique()
bk = pd.cut(Hm.s_final.abs(), [0, 5, 13, 23.4, 30, 70.2, 1e9], right=False)
print("\nHO Δ(B180_HB14 − LIVE) €/day by |Ŝ| bucket:\n", (dd.groupby(bk.to_numpy(), observed=True).sum() / nd).round(0).to_string())
for a in ("LIVE_Q60_HB14", "B180_HB14"):
    print(a, "mean |MW| by bucket:", pd.Series(np.abs(NV[a][0][m]), index=Hm.index).groupby(bk.to_numpy(), observed=True).mean().round(1).to_dict())
ddi = (P[("B180_HB14", "x1")] - P[("LIVE_Q60_HB14", "x1")])[~m & (H.day >= "2025-07-31").to_numpy() & (H.day <= "2026-04-25").to_numpy()]
Hi = H.loc[ddi.index]
bki = pd.cut(Hi.s_final.abs(), [0, 5, 13, 23.4, 30, 70.2, 1e9], right=False)
print("\nIS Δ(B180_HB14 − LIVE) €/day by |Ŝ| bucket:\n", (ddi.groupby(bki.to_numpy(), observed=True).sum() / Hi.day.nunique()).round(0).to_string())
# worst holdout days
d1 = dd.groupby(dd.index.floor("D")).sum().sort_values()
print("\nHO worst 5 Δ days:", d1.head(5).round(0).to_dict())
print("HO best 5 Δ days:", d1.tail(5).round(0).to_dict())
# exact-only
for wn, (a, b) in WIN.items():
    mm = ((H.day >= a) & (H.day <= b) & H.exact).to_numpy()
    s = st((P[("B180_HB14", "x1")] - P[("LIVE_Q60_HB14", "x1")])[mm])
    print(f"exact-only {wn}: {s['mean']:+,.0f}/d t {s['t']:+.2f} ex5 {s['ex5']/1e3:+.1f}k")
