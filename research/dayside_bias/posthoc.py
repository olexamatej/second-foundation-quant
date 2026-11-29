"""POST HOC (declared after out_eval.txt): B4short2 lost on both eras (z −2.19), so the one allowed fix variant is its mirror,
a constant long tilt. Dose check +1/+2/+3 and a symmetric-ladder control are reported, not used to choose.
  nice -n 19 .venv/bin/python research/dayside_bias/posthoc.py   # -> data/dayside_bias/{hist,live}_ph.parquet
"""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval as ev  # noqa: E402

def main():
    A = pd.read_parquet(ev.OUT / "tilts.parquet")[["t", "day", "era", "S", "ref", "spread", "dhat", "netload", "r"]]
    for c in (1.0, 2.0, 3.0):
        A[f"L{c:.0f}"] = c
    ev.V = ("base", "L1", "L2", "L3")
    ev.live_eval(A).to_parquet(ev.OUT / "live_ph.parquet")
    ev.hist_eval(A).to_parquet(ev.OUT / "hist_ph.parquet")

if __name__ == "__main__":
    main()
