"""R2V2 controls: is a day-filtered half-size gain just 'half size everywhere'? Uniform half, and half on the
complement of the C1/C1b day flags. Same engine and stats as analyse.py (imported).
Run: .venv/bin/python -I research/deep_audit/r2v_R2V2/control.py"""
import sys; sys.argv = ["x"]
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    import analyse as A
import pandas as pd
for cap in (60, 180):
    for k in (0.0195, 0.0087, 0.028):
        F_, Hh = A.pnl("f", cap, k), A.pnl("h", cap, k)
        base = F_.where(~A.NIGHT, 0.0); half = Hh.where(~A.NIGHT, 0.0)
        print(f"cap {cap} K {k}")
        print(A.row("half size all days", half - base))
        for col in ("asbar", "abar"):
            m, th = A.daymask(col, 1 / 3, hi=False)
            mm = pd.Series(m, index=A.H.index)
            print(A.row(f"half on NOT-{col} days (complement)", half.where(~mm, base) - base))
            print(A.row(f"half on {col} days", half.where(mm, base) - base))
