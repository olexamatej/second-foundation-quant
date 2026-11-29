"""Linear proxy test: add a gate-legal fundamental tilt to our S-hat.

Position per hour q = sign(S') * min(cap, beta*|S'|/(2K)), beta 0.05, K 0.0195, cap 180.
PnL_h = q*spread - K*q^2 (own-impact cost). Paired daily delta vs S' = S-hat.
Day-level features are z-scored with fixed 2023-24 archive mean/sd (gate-legal, no lookahead).
Hourly features (fund_deveq, load_dev4) are already in EUR/MWh (implied spread).
Eras: r2 (60 MW game, S-hat from logs + recomputed s_final archive; evaluated at cap 180)
and r3 (180 MW, logged gate S-hat). Also a logged-book variant on r3: base = our actual
logged hourly net, delta added on top.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from predict import add_feats  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
O = ROOT / "data/lead180_fund"
BETA, K, CAP = 0.05, 0.0195, 180.0

DAYF = ["thermal_ann", "resid_load", "solar_lvl", "net_margin"]
CANDS = {  # name: (feature, kind, gamma)  S' = S + gamma * x   (day x as z)
    "FD_0.5": ("fund_deveq", "hour", 0.5),
    "FD_1.0": ("fund_deveq", "hour", 1.0),
    "WDEV4_0.5": ("wind_dev4", "hour", 0.5),
    "LD4_0.5": ("load_dev4", "hour", 0.5),
    "SKW_0.5": ("skw_dev", "hour", 0.5),
    "SKW_1.0": ("skw_dev", "hour", 1.0),
    "TH_+3": ("thermal_ann", "day", 3.0),
    "RL_+3": ("resid_load", "day", 3.0),
    "SOL_-3": ("solar_lvl", "day", -3.0),
    "NM_-3": ("net_margin", "day", -3.0),
}


def qpos(s, cap=CAP):
    return np.sign(s) * np.minimum(cap, BETA * np.abs(s) / (2 * K))


def pnl(q, y):
    return q * y - K * q**2


def skill_dev(h: pd.DataFrame, win=28, lag=2) -> pd.Series:
    """Provider-skill view: weights ~ 1/MSE over the trailing `win` settled days, lagged
    `lag` days (day D-2 is the last fully realised day at the D-1 12:00 gate).
    Returns sum over techs of c*(skill_view - da_view) in EUR/MWh."""
    C = {"wind": -0.0191, "solar": -0.0195, "load": 0.0211}
    tot = np.zeros(len(h))
    days = h.day.values
    for tech, c in C.items():
        err2 = pd.DataFrame({f"e{k}": (h[f"{tech}_f{k}"] - h[f"{tech}_real"]) ** 2 for k in range(1, 5)})
        err2["day"] = days
        dmse = err2.groupby("day").mean().sort_index()
        roll = dmse.rolling(win, min_periods=7).mean().shift(lag)
        w = 1.0 / roll.clip(lower=1.0)
        w = w.div(w.sum(axis=1), axis=0).reindex(days)
        P = np.column_stack([h[f"{tech}_f{k}"].values for k in range(1, 5)])
        sv = np.nansum(P * w.values, axis=1)
        dev = c * (sv - h[f"{tech}_view"].values)
        tot += np.where(np.isnan(w.values).any(axis=1), 0.0, dev)
    return pd.Series(tot, index=h.index)


def load():
    hist = add_feats(pd.read_parquet(O / "hist_hourly.parquet"))
    hd = hist.groupby("day")[DAYF].mean()
    mu, sd = hd.mean(), hd.std()
    sf = pd.read_parquet(ROOT / "data/shat_full.parquet")
    sf["t"] = pd.to_datetime(sf.delivery_utc)
    out = {}
    parts = []
    for era in ("r2", "r3"):
        h = pd.read_parquet(O / f"{era}_hourly.parquet")
        h["day"] = h.day.astype(str)
        h["era"] = era
        if era == "r2":
            h = h.merge(sf[["t", "s_final"]], on="t", how="left")
            h["s_hat"] = h.s_hat.fillna(h.s_final)
            h = h.drop(columns="s_final")
        parts.append(h)
    allh = pd.concat(parts).sort_values("t").reset_index(drop=True)
    allh["skw_dev"] = skill_dev(allh)  # on the joined r2+r3 timeline so the trailing window carries over
    for era in ("r2", "r3"):
        h = allh[allh.era == era]
        h = add_feats(h[h.spread.notna() & h.s_hat.notna()])
        dm = h.groupby("day")[DAYF].transform("mean")
        for c in DAYF:
            h[f"z_{c}"] = (dm[c] - mu[c]) / sd[c]
        out[era] = h.reset_index(drop=True)
    return out


def logged_net():
    net = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        j = json.loads(line)
        for hh in j["hours"]:
            t = pd.Timestamp(f"{j['day']} {hh['hour']}:00", tz="UTC")
            sgn = 1 if hh["side"] == "buy" else -1
            net[t] = net.get(t, 0.0) + sgn * hh["filled"]
    return pd.Series(net)


def summarize(dd: pd.Series):
    n = len(dd)
    t = dd.mean() / dd.std() * np.sqrt(n) if dd.std() > 0 else 0.0
    ex5 = dd.drop(dd.nlargest(5).index).mean()
    return dd.mean(), t, ex5, n


def main():
    E = load()
    net = logged_net()
    rows = []
    monthly = {}
    for name, (f, kind, g) in CANDS.items():
        rec = {"cand": name}
        for era, h in E.items():
            x = h[f] if kind == "hour" else h[f"z_{f}"]
            s0, s1 = h.s_hat.values, h.s_hat.values + g * x.values
            y = h.spread.values
            d = pd.DataFrame({"day": h.day, "b": pnl(qpos(s0), y), "c": pnl(qpos(s1), y)})
            dd = d.groupby("day").apply(lambda z: z.c.sum() - z.b.sum(), include_groups=False)
            base = d.groupby("day").b.sum()
            m, t, ex5, n = summarize(dd)
            rec.update({f"{era}_base": base.mean(), f"{era}_d": m, f"{era}_t": t, f"{era}_ex5": ex5, f"{era}_n": n})
            if era == "r2":
                for sub, msk in (("r2a", dd.index < "2026-01-01"), ("r2b", dd.index >= "2026-01-01")):
                    mm, tt, _, _ = summarize(dd[msk])
                    rec[f"{sub}_t"] = tt
            if era == "r3":
                monthly[name] = dd.groupby(dd.index.str[:7]).mean()
                # logged-book variant: actual logged net + model delta
                q0 = net.reindex(h.t).fillna(0.0).values
                dq = qpos(s1) - qpos(s0)
                q1 = np.clip(q0 + dq, -CAP, CAP)
                dl = pd.Series(pnl(q1, y) - pnl(q0, y), index=h.day).groupby(level=0).sum()
                ml, tl, exl, _ = summarize(dl)
                rec.update({"r3log_d": ml, "r3log_t": tl, "r3log_ex5": exl})
        z = (rec["r2_t"] + rec["r3_t"]) / np.sqrt(2)
        same = np.sign(rec["r2_t"]) == np.sign(rec["r3_t"])
        tierA = rec["r2_t"] >= 2 and rec["r3_d"] >= 0 and rec["r3_ex5"] > 0 and rec["r2_ex5"] > 0
        tierB = same and z >= 2
        rec["z_comb"] = z
        rec["verdict"] = "PASS_A" if tierA else ("PASS_B" if tierB else ("PROMISING" if (same and rec["r3_t"] > 0 and z >= 1) else "KILL"))
        rows.append(rec)
    R = pd.DataFrame(rows).set_index("cand")
    with pd.option_context("display.float_format", "{:,.2f}".format, "display.width", 250):
        print(f"base S-hat proxy: r2 {R.r2_base.iloc[0]:,.0f} EUR/d, r3 {R.r3_base.iloc[0]:,.0f} EUR/d (beta {BETA}, K {K}, cap {CAP})")
        print(R.drop(columns=["r2_base", "r3_base"]).to_string())
        print("\nr3 monthly delta EUR/d:")
        print(pd.DataFrame(monthly).round(0).to_string())
    R.to_csv(O / "proxy_results.csv")


if __name__ == "__main__":
    main()
