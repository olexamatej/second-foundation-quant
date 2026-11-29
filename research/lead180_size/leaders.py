"""Leaders' size, concentration and payoff profile at 180 MW (r3) vs 60 MW (r2), from the krejzac mirror only.

Rivals' hourly positions are not published, so size is inferred from day PnL:
  eff_mw   = sd(team day PnL) / sd(full_buy day PnL) * cap   (exposure scale, any direction)
  fb_beta  = OLS slope of team PnL on full_buy PnL            (net long exposure as share of cap)
  orc_beta = slope on oracle PnL after full_buy               (hour-by-hour skill/volume beyond a flat long)
  ours_beta= slope on a sign(S_hat)*cap book                  (do they trade our signal?)
  |implied| = mean |implied_avg_mw| on days krejzac can define it.
Run: .venv/bin/python -I research/lead180_size/leaders.py
"""
import glob
import json
import sys

import numpy as np
import pandas as pd

ROOT = "/home/dev/projects/personal/second-foundation-quant"
OUT = f"{ROOT}/data/lead180_size"


def load_days():
    teams, days, hours = [], [], []
    for f in sorted(glob.glob(f"{ROOT}/data/krejzac/days/*.json")):
        d = json.load(open(f))
        if not d.get("complete"):
            continue
        b = d["benchmarks"]
        days.append(dict(day=d["day"], cap=d["cap_mw"], fb=b["full_buy_eur"], orc=b["oracle_eur"],
                         mean_spread=b["mean_spread_eur_mwh"], hb=b["hourly_bias_eur"]))
        for t in d["teams"]:
            teams.append(dict(day=d["day"], cap=d["cap_mw"], team=t["team_name"], pnl=t["pnl_eur"],
                              imp=t["implied_avg_mw"], rank=t["day_rank"], style=t["inferred_style"]))
        for h in d["hours"]:
            hours.append(dict(day=d["day"], hour=h["hour_utc"], da=h["day_ahead_price_eur_mwh"],
                              y=h["spread_eur_mwh"], drv=h["dominant_driver"]))
    return pd.DataFrame(teams), pd.DataFrame(days), pd.DataFrame(hours)


def shat_series():
    """Gate S_hat per (day, hour): logged shat_final where present, else sf_r5_nh s_final (2025-01..2026-08)."""
    s = pd.read_parquet(f"{ROOT}/research/sf_r5_nh/out/shat_full.parquet")
    s["hour"] = pd.to_datetime(s.delivery_utc).dt.hour
    S = {(r.day, r.hour): r.s_final for r in s.itertuples()}
    for line in open(f"{ROOT}/runs/live/shat_final.jsonl"):
        r = json.loads(line)
        sh = r["s_hat"] if isinstance(r["s_hat"], list) else json.loads(r["s_hat"])
        pr = r["products"] if isinstance(r["products"], list) else eval(r["products"])
        for p, v in zip(pr, sh):
            S[(p[:10], int(p[11:13]))] = float(v)
    return S


def ols(y, X):
    X = np.column_stack([np.ones(len(y))] + list(X))
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    cov = np.linalg.inv(X.T @ X) * (e @ e) / (len(y) - X.shape[1])
    return b[1:], (b / np.sqrt(np.diag(cov)))[1:]


def profile(T, D, cap, label, names):
    t = T[T.cap == cap]
    dd = D[D.cap == cap].set_index("day")
    piv = t.pivot_table(index="day", columns="team", values="pnl")
    rows = []
    for name in piv.columns:
        p = piv[name].dropna()
        x = dd.loc[p.index]
        fb, orc, sb = x.fb.values, x.orc.values, x.sbook.values
        top5 = p.sort_values(ascending=False).head(5).sum()
        (bfb,), (tfb,) = ols(p.values, [fb])
        (bfb2, bo, bs), (_, to, ts) = ols(p.values, [fb, orc, sb])
        imp = t[(t.team == name) & t.imp.notna()].imp
        wins, losses = p[p > 0], p[p < 0]
        rows.append(dict(team=name, n=len(p), total_k=p.sum() / 1e3, mean=p.mean(), t=p.mean() / p.std() * np.sqrt(len(p)),
                         ex5_k=(p.sum() - top5) / 1e3, top5_share=top5 / p.sum() if p.sum() > 0 else np.nan,
                         win=(p > 0).mean(), avg_win=wins.mean(), avg_loss=losses.mean(),
                         payoff=wins.mean() / -losses.mean() if len(losses) else np.nan,
                         eff_mw=p.std() / np.std(fb) * cap, fb_beta=bfb, fb_t=tfb, orc_beta=bo, orc_t=to,
                         ours_beta=bs, ours_t=ts, abs_imp=imp.abs().mean(), full_share=(imp.abs() > 0.95 * cap).mean(),
                         flat_share=(p.abs() < 1).mean()))
    R = pd.DataFrame(rows).sort_values("total_k", ascending=False).reset_index(drop=True)
    R.index += 1
    print(f"\n=== {label}: cap {cap:g} MW, {len(dd)} days {dd.index.min()}..{dd.index.max()} ===")
    cols = ["team", "n", "total_k", "mean", "t", "ex5_k", "top5_share", "win", "avg_win", "avg_loss", "payoff",
            "eff_mw", "fb_beta", "fb_t", "orc_beta", "orc_t", "ours_beta", "ours_t", "abs_imp", "full_share", "flat_share"]
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.float_format", "{:.2f}".format):
        print(R[cols].to_string())
    return R


def main():
    T, D, H = load_days()
    S = shat_series()
    H["s"] = [S.get((d, h), np.nan) for d, h in zip(H.day, H.hour)]
    cap_of = D.set_index("day").cap
    H["cap"] = H.day.map(cap_of)
    # our-signal book: sign(S_hat)*cap in hours 06-23 (where we trade), ex own impact; NaN S -> 0
    H["sb"] = np.sign(H.s.fillna(0)) * H.cap * H.y * (H.hour >= 6)
    D = D.merge(H.groupby("day").sb.sum().rename("sbook"), on="day", how="left").fillna({"sbook": 0})
    T.to_parquet(f"{OUT}/teams.parquet"); D.to_parquet(f"{OUT}/days.parquet"); H.to_parquet(f"{OUT}/hours.parquet")
    print("S_hat coverage of hours by cap:", H.groupby("cap").s.apply(lambda v: round(v.notna().mean(), 2)).to_dict())
    names = ["Shift Happens", "Mixstars", "Meow", "Pastikari", "Els Quantre Fantàstics", "fritezovane opice", "Gaians", "bahnaci.cz"]
    r3 = profile(T, D, 180.0, "r3", names)
    r2 = profile(T, D, 60.0, "r2", names)
    r3.to_csv(f"{OUT}/profile_r3.csv"); r2.to_csv(f"{OUT}/profile_r2.csv")

    # month breakdown for named teams at 180 + their 60 MW mean
    t = T[T.cap == 180.0].copy(); t["m"] = t.day.str[:7]
    print("\n=== r3 monthly PnL k EUR (named) ===")
    print((t[t.team.isin(names)].pivot_table(index="team", columns="m", values="pnl", aggfunc="sum") / 1e3).round(0).to_string())
    print("\n=== r3 monthly mean |PnL| per day k EUR (size proxy, named) ===")
    print((t[t.team.isin(names)].assign(a=t.pnl.abs()).pivot_table(index="team", columns="m", values="a", aggfunc="mean") / 1e3).round(1).to_string())
    dm = D[D.cap == 180.0].assign(m=lambda x: x.day.str[:7]).groupby("m").agg(fb_k=("fb", lambda v: v.sum() / 1e3), sd_fb_k=("fb", lambda v: v.std() / 1e3), orc_k=("orc", lambda v: v.mean() / 1e3), sbook_k=("sbook", lambda v: v.sum() / 1e3), n=("fb", "size"))
    print("\nmarket by month (180):\n", dm.round(1).to_string())

    # conviction vs |spread| and vs our S_hat at day level, 180
    dd = D[D.cap == 180.0].set_index("day")
    Hs = H[(H.cap == 180.0) & (H.hour >= 6)]
    sm = Hs.groupby("day").s.mean()
    print("\n=== r3 day-level: does |team PnL| scale with |full_buy| (big days) and team implied with mean S_hat? ===")
    for n in names:
        tt = t[t.team == n].set_index("day")
        a = tt.pnl.abs(); f = dd.fb.abs().reindex(a.index)
        imp = tt.imp.dropna(); s_ = sm.reindex(imp.index)
        ok = s_.notna()
        c2 = np.corrcoef(imp[ok], s_[ok])[0, 1] if ok.sum() > 5 else np.nan
        sgn = (np.sign(tt.pnl) == np.sign(dd.fb.reindex(tt.index))).mean()
        print(f"{n:24s} corr(|pnl|,|fb|) {np.corrcoef(a, f)[0, 1]:+.2f}  corr(implied, meanS) {c2:+.2f} (n {ok.sum()})  P(sign pnl = sign fb) {sgn:.2f}")


if __name__ == "__main__":
    sys.exit(main())
