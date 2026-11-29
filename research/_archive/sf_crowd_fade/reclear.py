"""(b) Re-clear against the stored live curves, live book = v2rs-kguard-nosolar-thermal-nuc-h13 (+20/+10 ladder,
H13 WEAK_S 13) with hours 00–05 UTC dropped (-nonight), 60 MW / 10 orders. Uses research/shadow_eval/evaluate.py
(curve, remove, clear_book, infer, book, known_da) unchanged; read-only, no API.

Per live day (v2rs*, no fuel-trailing, D̂ store present): invert the live tranches to (Ŝ_live, ref) with the ladder
that was live that day (WEAK_S 0 before 01-26, 13 from H13), remove our live tranches from the curve, then clear
  base = current live book on Ŝ_live
  cand = current live book on Ŝ_live − K·net_hat      (net_hat from frame.py fits, gate-legal)
  tilt = current live book on Ŝ_live + mean(−K·net_hat) over the scored block (control)
Realised' = realised + Kr·own_live − Kr·net_cf (realised-side self-impact Kr only; DA impact from the re-clear).
Fits: B days use the A-fit (X:A→B); F days use the A∪B fit. Run: .venv/bin/python -I reclear.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT / "research/shadow_eval")); sys.path.insert(0, str(ROOT))
import frame as fr  # noqa: E402
import evaluate as ev  # noqa: E402
from bot import strategy_v2rd as v2rd  # noqa: E402

KR = ev.K_REALISED
NIGHT = set(range(6))
H13 = "2026-01-26"
import os
REF = os.environ.get("SF_FADE_REF", "implied")  # implied (primary) | store (D̂ store + bias, sensitivity)
CANDS = {"c1": ("S+lag", fr.K), "c1h": ("S+lag", fr.K / 2), "c3": ("lag", fr.K)}


def live_days():
    """Last non-voided revision per day; the local log (live writer since 2026-11-28) overrides the VM copy."""
    out = {}
    for src in ("/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")):
        best = {}
        for line in open(src):
            r = json.loads(line)
            if r.get("voided_by") is None and (r["day"] not in best or r.get("revision", 0) >= best[r["day"]].get("revision", 0)):
                best[r["day"]] = r
        out.update(best)
    return out


def dhat():
    out = {}
    for p in ("/tmp/sfx/shadow/v2rd_dhat.jsonl", str(ROOT / "runs/live/v2rd_dhat.jsonl")):
        for line in open(p):
            try:
                r = json.loads(line); out[pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")] = float(r["d_hat"])
            except Exception:
                continue
    return out


def infer(live, ref_reb, day):
    """Ŝ and ref from the live tranches with the ladder that was live that day."""
    if day < H13:
        ev.v2rs.WEAK_S = 0.0
        return ev.infer(live, ref_reb, 60.0, 10)
    ev.v2rs.WEAK_S = 13.0
    s, ref, capped, ri = ev.infer(live, ref_reb, 60.0, 10)
    if capped and np.isfinite(s) and abs(s) >= 13.0:  # weak assumption inconsistent: aggressive half was at +20
        ev.v2rs.WEAK_S = 0.0
        s2, *_ = ev.infer(live, ref_reb, 60.0, 10)
        ev.v2rs.WEAK_S = 13.0
        if np.isfinite(s2) and abs(s2) >= 13.0:
            s = s2
    return s, ref, capped, ri


def nhat_table(s):
    """net_hat per (fit block, candidate) for every hour of B and F."""
    A = s[s.index < fr.B0]; B = s[(s.index >= fr.B0) & (s.index < fr.F0)]; F = s[s.index >= fr.F0]
    out = {}
    for cn, (which, kk) in CANDS.items():
        nb = pd.Series(fr.X(B, which) @ fr.fit(A, which), index=B.index)
        nf = pd.Series(fr.X(F, which) @ fr.fit(pd.concat([A, B]), which), index=F.index)
        out[cn] = pd.concat([nb, nf])
    return out


def main():
    s = fr.load()
    NH = nhat_table(s)
    # constant long tilt matched in size: block mean of −K·net_hat over the hours the book trades (06–23)
    TILT = {}
    for cn, (which, kk) in CANDS.items():
        x = NH[cn][~NH[cn].index.hour.isin(list(NIGHT))]
        for blk, sel in (("B", x.index < fr.F0), ("F", x.index >= fr.F0)):
            TILT[(cn, blk)] = float(np.mean(-kk * x[sel]))
    print("tilt €/MWh", {k: round(v, 2) for k, v in TILT.items()})
    days = live_days()
    da_known = ev.known_da(days)
    dh = dhat()
    hrs, rep, skipped = [], [], []
    for day in sorted(days):
        if not (fr.B0 <= day <= fr.END):
            continue
        r = days[day]
        if not r["strategy"].startswith("v2rs") or "fuel" in r["strategy"]:
            skipped.append((day, r["strategy"])); continue
        cv = ev.curve(day) or {}
        if not cv:
            skipped.append((day, "no curve")); continue
        D = pd.Timestamp(day, tz="UTC"); gate = D - pd.Timedelta(hours=12)
        b, nb = v2rd.bias(da_known[da_known.delivery_utc < D], gate, dh)
        if nb < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0
        by_h = {}
        for h in r["hours"]:
            by_h.setdefault(int(h["hour"]), []).append(h)
        blk = "B" if day < fr.F0 else "F"
        for hour, hs in sorted(by_h.items()):
            t = D + pd.Timedelta(hours=hour)
            if hs[0].get("realised") is None or t not in dh or t not in cv or hour in NIGHT:
                continue
            live = [(h["side"], float(h["price"]), float(h["mw"])) for h in hs]
            if len({x[0] for x in live}) != 1:
                continue
            sg = 1.0 if live[0][0] == "buy" else -1.0
            s_l, ref, capped, ref_imp = infer(live, dh[t] + b, day)
            sf = s.s_final.get(t, np.nan)
            if REF == "implied" and capped and np.isfinite(sf) and np.sign(sf) == sg:
                # capped: limits identify only ref + sg·|Ŝ|; take Ŝ from the rebuilt live chain (uncapped-hour match
                # median 0.015 €) and read ref off the live limits, so the base book reproduces the live limits
                s_l = sg * max(abs(sf), 2 * ev.K_LIVE * 60.0 * 1.0001)
                ev.v2rs.WEAK_S = 0.0 if day < H13 else 13.0
                b0 = ev.book(s_l, 0.0, 60.0, 10)
                if len(b0) == len(live):
                    ref = float(np.mean(np.sort([x[1] for x in live]) - np.sort([x[1] for x in b0])))
            if not np.isfinite(s_l):
                continue
            ev.v2rs.WEAK_S = 0.0 if day < H13 else 13.0
            a_then = ev.book(s_l, ref, 60.0, 10)
            ev.v2rs.WEAK_S = 13.0  # current live ladder for every arm
            lp, ap = np.sort([x[1] for x in live]), np.sort([x[1] for x in a_then])
            c0 = ev.remove(cv[t], live)
            own = sg * sum(float(h["filled"] or 0.0) for h in hs)
            rep.append(dict(day=day, hour=hour, capped=capped, n_live=len(live), n_a=len(a_then),
                            lim_absdiff_max=float(np.max(np.abs(lp - ap))) if len(lp) == len(ap) else np.nan,
                            ref_gap=(ref_imp - (dh[t] + b)) if np.isfinite(ref_imp) else np.nan,
                            s_live=s_l, s_final=sf))
            rec = dict(day=day, hour=hour, blk=blk, s_live=s_l)
            arms = {"base": s_l}
            for cn, (which, kk) in CANDS.items():
                nh = NH[cn].get(t, np.nan)
                if np.isfinite(nh):
                    arms[cn] = s_l - kk * nh
                    arms[f"tilt_{cn}"] = s_l + TILT[(cn, blk)]
                    rec[f"shift_{cn}"] = -kk * nh
            for an, sh in arms.items():
                tr = ev.book(sh, ref, 60.0, 10)
                da, f = ev.clear_book(c0, tr)
                net = sum((1.0 if x[0] == "buy" else -1.0) * fi for x, fi in zip(tr, f))
                rec[f"mw_{an}"] = net
                for k in KR:
                    real0 = hs[0]["realised"] + k * own
                    rec[f"pnl_{an}_{k}"] = net * (real0 - k * net - da) if np.isfinite(da) else 0.0
                rec[f"da_{an}"] = da
            rec["realised"] = hs[0]["realised"]; rec["own"] = own
            hrs.append(rec)
    H = pd.DataFrame(hrs); R = pd.DataFrame(rep)
    H.to_parquet(HERE / f"out/reclear_hours_{REF}.parquet"); R.to_csv(HERE / f"out/reclear_repro_{REF}.csv", index=False)
    print("skipped", len(skipped), skipped[:5], "...")
    print("repro: hours", len(R), "| limit |Δ| p50/p99/max", R.lim_absdiff_max.quantile([.5, .99, 1]).round(3).tolist(),
          "| uncapped ref gap max", R.ref_gap.abs().max().round(3),
          "| corr(s_live, s_final)", R[["s_live", "s_final"]].corr().iloc[0, 1].round(3),
          "| |s_live−s_final| p50", (R.s_live - R.s_final).abs().median().round(3))


if __name__ == "__main__":
    main()
