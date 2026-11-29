"""POST-HOC (not pre-registered): components of the tilts vs Q60-HB14. 10-15 at 90/120 alone; 20-23 at 30 / 0 alone; holdout months."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import load, reclear, pnl, stats, TUNE, HOLD
recs, H = load(); hr = H.hour.to_numpy(); day = hr >= 6
base = np.where(day, 60.0, 0.0); nb, pb, _ = reclear(recs, base); Pb = pnl(H, nb, pb)
mid = (hr >= 10) & (hr <= 15); eve = hr >= 20
for nm, cap in [("mid90", np.where(mid, 90, base)), ("mid120", np.where(mid, 120, base)), ("eve30", np.where(eve, 30, base)), ("eve0", np.where(eve, 0, base)),
                ("flat90", np.where(day, 90.0, 0)), ("flat120", np.where(day, 120.0, 0))]:
    n, pc, _ = reclear(recs, cap); dh = pnl(H, n, pc) - Pb
    s = [stats(H, dh, w) for w in (TUNE, HOLD)]
    print(f"{nm:8s} TUNE {s[0]['mean']:+,.0f} t {s[0]['t']:+.2f} ex5 {s[0]['ex5']/1e3:+.0f}k | HOLD {s[1]['mean']:+,.0f} t {s[1]['t']:+.2f} ex5 {s[1]['ex5']/1e3:+.0f}k mo " + " ".join(f"{k[2:]}:{v:+.0f}" for k, v in s[1]['mo'].items()))
