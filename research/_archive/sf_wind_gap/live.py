"""Live scoring of the 5 pre-registered candidates against the REBUILT current-config book
(v2rs-kguard-nosolar-thermal-nuc-h13-nonight, Ŝ' = Ŝ_v2r + drift + thermal via research/sf_shadow Panel; inputs
F25 = data/sf_mayjun/feats25.parquet, F26 = data/sf_shadow/feats.parquet). Comparing variants to a rebuilt book makes
the result independent of the second writer on our account (since ~2026-06-22).
  proxy  : q = sgn·min(60·m, |Ŝ'|/0.039), pnl = q·spread − 0.02q², hours 06-23, all live days 2025-01-10..2026-07-16
  reclear: research/sf_mayjun/cf.py method on every day with released DA curves: remove the settled book from the
           curve (2026: runs/live/pnl.jsonl; 2025: krejzac net as a price-insensitive order), add the variant's
           rs.ladder tranches (cap 60·m, 10 orders), clear, realised = settle + K·net_settled − K·net, K = 0.0195.
-> /tmp/sf_wind_gap_live.parquet (per day, per variant: proxy and reclear)"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/sf_mayjun"))
import cf  # noqa: E402  (puts sf_shadow/run.py etc on the path)
sh = cf.sh
from bot import strategy_v2rs as rs, strategy_v2rd as rd  # noqa: E402

V = ["base", "W1", "W2", "W3", "W4", "W5"]
K = 0.0195


def main():
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet"); F25 = cf.feats25()
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index(); F = F[~F.index.duplicated(keep="last")]
    sp_s = sh.realised_spreads(); P = sh.Panel(F, sp_s)
    import livedata as ld
    _, mk, _ = ld.round_data()
    WF = pd.read_parquet("/tmp/sf_wind_gap_wf.parquet"); WF = WF[WF.src == "live"]
    lo26, kn = cf.live_orders26(), cf.krejzac_net()
    lim = cf.DEF26; n = 10; lo, hi = -500.0, 1200.0
    rows = []
    for day in P.days:
        ds = str(day.date())
        if ds < "2025-01-10":
            continue
        hrs = [day + pd.Timedelta(hours=h) for h in range(24)]
        spr = sp_s.reindex(hrs)
        if spr.isna().any() or len(P.F[P.F.index.floor("D") == day]) != 24:
            continue
        S = P.S(day); f = P.F[P.F.index.floor("D") == day]
        w = WF.reindex(hrs)
        gate = sh.gate_of(day)
        dhat = P.F.d_hat[P.F.index < day].to_dict(); da = sh.known_da(day)
        b, nb = rd.bias(da, gate, dhat)
        if nb < rd.MIN_HOURS or not np.isfinite(b) or abs(b) > rd.MAX_ABS_BIAS:
            b = 0.0
        cv = cf.curves(ds)
        row = {"day": ds, "wfeat": bool(w.wmean.notna().all())}
        books = {v: {} for v in V}
        for v in V:
            prox = 0.0
            for i, t in enumerate(hrs):
                if t.hour in sh.NIGHT_OFF_UTC:
                    continue
                s = float(S[t]); m = 1.0
                if v != "base" and np.isfinite(w.at[t, f"{v}_dS"]):
                    s += float(w.at[t, f"{v}_dS"]); m = float(w.at[t, f"{v}_m"])
                if not np.isfinite(s) or s == 0:
                    continue
                q = np.sign(s) * min(60.0 * m, abs(s) / (2 * sh.K_REAL))
                prox += q * spr[t] - 0.02 * q * q
                books[v][t.hour] = rs.ladder(s, float(f.at[t, "d_hat"] + b), 60.0 * m, n, lo, hi)
            row[f"{v}_proxy"] = prox
        if cv is not None:
            if ds >= "2026":
                def live_fn(h, ds=ds):
                    lv = lo26.get((ds, h), [])
                    return [(sd, p, mw) for sd, p, mw, _ in lv], sum(fl if sd == "buy" else -fl for sd, _, _, fl in lv)
            else:
                def live_fn(h, ds=ds):
                    q = kn.get((ds, h), 0.0)
                    return ([("buy", np.inf, q)] if q > 0 else [("sell", -np.inf, -q)] if q < 0 else []), q
            res = cf.reclear(books, cv, mk, day, live_fn)
            for v in V:
                row[f"{v}_rc"] = float(res[v][K].sum())
        rows.append(row)
        if len(rows) % 50 == 0:
            print(ds, flush=True)
    pd.DataFrame(rows).to_parquet("/tmp/sf_wind_gap_live.parquet")


if __name__ == "__main__":
    main()
