"""Full-side crowd at 60 MW from /api/teams/day styles (compare crowd180: 20 MW had >=3 full-sell teams on 37/65 days, mean 5.4)."""
import json, glob, sys
import numpy as np
fs, fb, mw = [], [], []
for f in sorted(glob.glob(sys.argv[1] + "/td_*.json")):
    d = json.load(open(f))
    if not d.get("complete"): continue
    st = [t["inferred_style"] for t in d["teams"]]
    fs.append(sum(s == "Plný prodej" for s in st)); fb.append(sum(s == "Plný nákup" for s in st))
    m = [t["implied_avg_mw"] for t in d["teams"] if t["implied_avg_mw"] is not None and not t["is_us"]]
    if m: mw.append(sum(m))
fs, fb = np.array(fs), np.array(fb)
print(f"days {len(fs)}  full-sell teams mean {fs.mean():.2f}, days >=3: {(fs>=3).sum()}  | full-buy mean {fb.mean():.2f}, days >=3: {(fb>=3).sum()}")
print(f"implied others' net MW (days with data n={len(mw)}): mean {np.mean(mw):.0f}, mean |.| {np.mean(np.abs(mw)):.0f}")
