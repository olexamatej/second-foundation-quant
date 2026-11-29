"""Post-hoc (NOT pre-registered): β=0.10 book with HB14, MW cap 60/90/120/180, vs LIVE Q60 HB14. Imports verify_beta's frame."""
import runpy, sys, io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    g = runpy.run_path(__file__.replace("cap_sweep.py", "verify_beta.py"))
common, H, recs, np, pd = g["common"], g["H"], g["recs"], g["np"], g["pd"]
split_book, q_beta, s_all, shift, st, NV = g["split_book"], g["q_beta"], g["s_all"], g["shift"], g["st"], g["NV"]
for cap in (60.0, 90.0, 120.0, 180.0):
    def fn(j, r, cap=cap):
        s = float(s_all[j])
        if not np.isfinite(s) or s == 0.0:
            return []
        q = q_beta(s, cap)
        return split_book(s, float(r["d"]) + shift[j], q, q)
    nv = common.reclear_book(recs, fn)
    for wn, (a, b) in {"IS": ("2025-07-31", "2026-04-25"), "HO": ("2026-04-26", "2026-08-25")}.items():
        m = ((H.day >= a) & (H.day <= b)).to_numpy()
        out = []
        for gm in (0.0, 0.42, 0.62):
            x = pd.Series(common.pnl_hourly(H, *nv, gamma=gm) - common.pnl_hourly(H, *NV["LIVE_Q60_HB14"], gamma=gm), index=H.index)[m]
            s = st(x); lv = st(pd.Series(common.pnl_hourly(H, *nv, gamma=gm), index=H.index)[m])
            out.append(f"g{gm}: {s['mean']:+6.0f} t{s['t']:+.2f} ex5 {s['ex5']/1e3:+.0f}k" + (f" | worst {lv['worst']/1e3:.0f}k p05 {lv['p05']/1e3:.0f}k {s['months']}" if gm == 0 else ""))
        print(f"cap {cap:3.0f} {wn}: " + " || ".join(out))
