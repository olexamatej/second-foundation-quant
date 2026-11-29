import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
lb = json.loads((ROOT/"data/lead_corr_now/lb.json").read_text())
cum = pd.DataFrame({d: v["teams"] for d, v in lb.items()}).T.sort_index().ffill().fillna(0)
cum.index = pd.to_datetime(cum.index)
daily = cum.diff().iloc[1:]
US = "bahnaci.cz"
final = cum.iloc[-1].sort_values(ascending=False)
print("rank now:", list(final.index).index(US)+1, "/", len(final)); print(final.round(0).head(10).to_string())
top = [t for t in final.index[:7] if t != US][:6]
cols = [US]+top
# rank trajectory of us
rk = cum.rank(axis=1, ascending=False)
print("\nour rank monthly-end:"); print(rk[US].resample("ME").last().to_string())
m = daily[cols].resample("ME").sum()/1000
print("\nmonthly PnL kEUR:"); print(m.round(0).to_string())
print("\ndaily corr full:"); print(daily[cols].corr().round(2).loc[US].to_string())
for lo,hi in [("2025-01-01","2025-07-01"),("2025-07-01","2026-01-01"),("2026-01-01","2026-03-01"),("2026-03-01","2026-05-01")]:
    s = daily.loc[lo:hi, cols]
    print(f"\n{lo}..{hi} n={len(s)} corr w/ us:", s.corr().loc[US, top].round(2).to_dict())
    print("  mean/d:", (s.mean()).round(0).to_dict())
