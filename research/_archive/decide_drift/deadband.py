"""Spring-midday deadband test. Reuses research/spring_check harness exactly (same ladder,
same clear_book, same self-impact, same paired daily t vs base_v2rb).

Motivation (research/spring_check/item6_calibration_feeds.csv): in Mar-Jun 09-15 UTC every
|S_hat| bin below 25 has NEGATIVE realised edge ratio (-0.85,-1.27,-0.31,-0.40) and sign
accuracy 0.43-0.50, while >25 has +0.34 and carries nearly all of the block's PnL. Non-spring
is positive in every bin. So: stand down on low-conviction spring midday signals only.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2 as v2  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

SPRING_DIR = ROOT / "research" / "spring_check"


def tstat(x: pd.Series) -> float:
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0


def main() -> None:
    curves = load_curves(bk.newest_archive(bk.DEFAULT_HISTORY))
    for tag, fname in [("WITH FEEDS", "wf_v2rb_feeds.parquet"), ("WITHOUT FEEDS", "wf_v2rb_nofeeds.parquet")]:
        df = pd.read_parquet(SPRING_DIR / fname)
        df = df[df["ym"] >= "2023-02"].reset_index(drop=True)
        mid = df["hour"].between(9, 15).to_numpy()
        spr = df["month"].isin([3, 4, 5, 6]).to_numpy()
        spmid = spr & mid
        s_base = df["s_hat"].to_numpy(float)

        # variant = (s_hat array, boolean "suppress this hour" array)
        off = np.zeros(len(df), bool)
        variants = {
            "base_v2rb":      (s_base, off),
            "spmid_db10":     (s_base, spmid & (np.abs(s_base) < 10)),
            "spmid_db15":     (s_base, spmid & (np.abs(s_base) < 15)),
            "spmid_db25":     (s_base, spmid & (np.abs(s_base) < 25)),
            "allmid_db15":    (s_base, mid & (np.abs(s_base) < 15)),
        }
        print(f"\n==================== {tag} (2023-02..2024-12) ====================")
        for name, (_, sup) in variants.items():
            print(f"  {name:14s} suppressed hours = {int(sup.sum()):6d} "
                  f"({100.0*sup.sum()/len(df):.1f}% of all, {100.0*(sup&spmid).sum()/max(1,spmid.sum()):.1f}% of spring-midday)")

        for L in (20.0, 60.0, 180.0):
            daily = {}
            base_spr_d = None
            rows = []
            for name, (s_arr, sup) in variants.items():
                pnls = np.zeros(len(df))
                for i, r in enumerate(df.itertuples(index=False)):
                    if sup[i]:
                        continue
                    sf = float(s_arr[i])
                    if not (np.isfinite(sf) and np.isfinite(r.d_hat)):
                        continue
                    cv = curves.get(r.delivery_utc)
                    if cv is None or not np.isfinite(r.realised):
                        continue
                    lad = v2.ladder(sf, r.d_hat + r.d_bias, L, 1, -500.0, 1200.0)
                    if not lad:
                        continue
                    base, p, fills = clear_book(*cv, lad)
                    net = float(sum(f * (1.0 if o[0] == "buy" else -1.0) for f, o in zip(fills, lad)))
                    da_eff = r.da + (p - base)
                    real_eff = r.realised - REALISED_K_IMBALANCE * net
                    pnls[i] = net * (real_eff - da_eff)
                d_ser = pd.Series(pnls, index=df["day"]).groupby(level=0).sum()
                daily[name] = d_ser
                diff = d_ser - daily["base_v2rb"]
                d_spr = pd.Series(pnls[spr], index=df["day"].to_numpy()[spr]).groupby(level=0).sum()
                if name == "base_v2rb":
                    base_spr_d = d_spr
                diff_spr = d_spr - base_spr_d
                w1 = np.sort(pnls)[:max(1, int(round(0.01 * len(pnls))))].sum()
                rows.append({
                    "variant": name,
                    "all_pnl": round(pnls.sum()),
                    "diff_all": round(diff.sum()),
                    "t_all": round(tstat(diff), 2),
                    "spr_pnl": round(pnls[spr].sum()),
                    "diff_spr": round(diff_spr.sum()),
                    "t_spr": round(tstat(diff_spr), 2),
                    "spmid_pnl": round(pnls[spmid].sum()),
                    "w1pct": round(w1),
                    "sharpe": round(float(d_ser.mean() / d_ser.std(ddof=1) * np.sqrt(365)), 2),
                })
            print(f"\n  [{tag} @ {int(L)} MW]")
            print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
