import numpy as np, pandas as pd
from pathlib import Path
O = Path(__file__).resolve().parent / "out"
R = pd.read_csv(O / "hourly_reclear.csv"); P = pd.read_csv(O / "hourly_proxy.csv")
VS = ["tilt3", "tilt1.5", "rs3", "resdod-1", "resdod-2", "windanom+1", "m010_0.1"]
PER = {"Aug-Oct": ("2025-08-01", "2025-10-31"), "Nov-latest": ("2025-11-01", "2099"), "postH13 01-26+": ("2026-01-26", "2099"), "all 60MW": ("2025-07-31", "2099")}
def st(x):
    n = len(x); 
    if n < 3: return f"n{n}"
    t = x.mean() / x.std() * np.sqrt(n); ex = x.sum() - x.nlargest(5).sum()
    return f"{x.sum()/1e3:+6.1f}k t{t:+.2f} ex5 {ex/1e3:+.1f}k"
lines = []
for lab, df, suf in (("RECLEAR kr=0", R, ""), ("RECLEAR kr=0.0195", R, "|kr"), ("PROXY (fills all, no impact)", P, "")):
    lines.append(f"\n### {lab}\n| variant | " + " | ".join(f"{p} (n d)" for p in PER) + " |\n|---|" + "---|" * len(PER))
    base = df.groupby("day")["base" + suf].sum()
    row = "| base level |"
    for p, (a, b) in PER.items():
        x = base[(base.index >= a) & (base.index <= b)]; row += f" {x.sum()/1e3:+.0f}k ({len(x)}) |"
    lines.append(row)
    for v in VS:
        dd = df.groupby("day")[v + suf].sum() - base; row = f"| {v} |"
        for p, (a, b) in PER.items():
            row += " " + st(dd[(dd.index >= a) & (dd.index <= b)]) + " |"
        lines.append(row)
txt = "\n".join(lines); print(txt); (O / "stats.md").write_text(txt)
