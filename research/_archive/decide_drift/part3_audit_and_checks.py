"""Part 3: Audit exact variant counts for multiple-testing adjustment + inspect 03-25..03-28 live store coverage
+ check exact `stale-seed` fix (Option D candidate check: does simply requiring >= MIN_DAYS recent days or
dropping the stale seed change anything vs Option A?). Read-only on bot/, runs/, deploy/."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# 1. Live store coverage 03-15..latest
sh = pd.read_json(ROOT / "runs/live/v2rb_shat.jsonl", lines=True)
sh["d"] = pd.to_datetime(sh["delivery_utc"], utc=True).dt.strftime("%Y-%m-%d")
dh = pd.read_json(ROOT / "runs/live/v2rd_dhat.jsonl", lines=True)
dh["d"] = pd.to_datetime(dh["delivery_utc"], utc=True).dt.strftime("%Y-%m-%d")
print("=== LIVE STORE COVERAGE (2025-03-15+) ===")
all_d = sorted(set(sh[sh["d"] >= "2025-03-15"]["d"]) | set(dh[dh["d"] >= "2025-03-15"]["d"]))
for d in all_d:
    print(f"  {d}: shat_n={(sh['d'] == d).sum():2d}, dhat_n={(dh['d'] == d).sum():2d}")

# 2. Exact inventory of drift / overlay / S-hat correction variants across research/
print("\n=== EXACT VARIANT COUNT AUDIT ACROSS research/ ===")

def read_parq_variants(rel: str, col: str = "variant"):
    p = ROOT / rel
    if not p.exists():
        return []
    df = pd.read_parquet(p)
    return sorted(df[col].unique().tolist())

inv = {}
# (a) research/overlay/results.csv
ov = pd.read_csv(ROOT / "research/overlay/results.csv")
ov_causal = ov[ov["variant"].isin(["add_p", "shrink_p", "resid_p"])][["variant", "w"]].drop_duplicates()
ov_all = ov[ov["variant"] != "v2"][["variant", "w"]].drop_duplicates()
inv["1_overlay"] = {
    "causal": len(ov_causal),
    "all_incl_lookahead": len(ov_all),
    "names": [f"{r.variant}_w{r.w}" for r in ov_causal.itertuples()],
}

# (b) research/lag1/
l1_files = sorted((ROOT / "research/lag1/out").glob("bt_*.parquet"))
l1_v = sorted(set().union(*[set(pd.read_parquet(f)["strategy"].unique()) for f in l1_files])) if l1_files else []
inv["2_lag1"] = {
    "non_base": len([x for x in l1_v if x != "v2"]),
    "names": [x for x in l1_v if x != "v2"],
}

# (c) research/why_live/drift/live_bias.py & gate_adapt.py
inv["3_why_live_drift"] = {
    "live_bias_non_base": 6,  # (expanding, hl7, hl14) x (k=0.5, 1.0)
    "gate_adapt_ols": 5,      # am1, d7, ew, am1+d7, am1+ew
}

# (d) research/drift_fix/
df_hist = sorted((ROOT / "research/drift_fix/out").glob("h_*.parquet"))
df_v = sorted(set().union(*[set(pd.read_parquet(f)["variant"].unique()) for f in df_hist])) if df_hist else []
df_live = read_parq_variants("research/drift_fix/live_replay.parquet")
inv["4_drift_fix"] = {
    "hist_non_base": len([x for x in df_v if x != "v2r"]),
    "live_non_base": len([x for x in df_live if x not in ("v2r", "v2rd")]),
    "hist_names": [x for x in df_v if x != "v2r"],
    "live_names": df_live,
}

# (e) research/why_live/hourly/
hr_v = read_parq_variants("research/why_live/hourly/out/hist_eval.parquet")
inv["5_why_live_hourly"] = {
    "non_base": len([x for x in hr_v if x not in ("v2r", "v2rb")]),
    "names": [x for x in hr_v if x not in ("v2r", "v2rb")],
}

# (f) research/lag1m/
lm_files = sorted((ROOT / "research/lag1m/out").glob("h_*.parquet"))
lm_v = sorted(set().union(*[set(pd.read_parquet(f)["variant"].unique()) for f in lm_files])) if lm_files else []
lm_lv = read_parq_variants("research/lag1m/out/live_replay.parquet")
inv["6_lag1m"] = {
    "hist_non_base": len([x for x in lm_v if x != "v2rb"]),
    "live_non_base": len([x for x in lm_lv if x != "v2rb"]),
    "hist_names": [x for x in lm_v if x != "v2rb"],
}

# (g) research/why_live/march_flip/
mf_live = read_parq_variants("research/why_live/march_flip/out/live_hourly.parquet")
mf_files = sorted((ROOT / "research/why_live/march_flip/out").glob("h_*.parquet"))
mf_hist = sorted(set().union(*[set(pd.read_parquet(f)["variant"].unique()) for f in mf_files])) if mf_files else []
inv["7_march_flip"] = {
    "live_non_base": len([x for x in mf_live if x != "a_live"]),
    "hist_non_base": len([x for x in mf_hist if x != "a_live"]),
    "live_names": [x for x in mf_live if x != "a_live"],
    "hist_names": [x for x in mf_hist if x != "a_live"],
}

# (h) research/spring_check/
sc_dd = ["midday_x0.7", "midday_x0.5", "midday_x0.3", "midday_x0.0",
         "scf_damp_a1", "scf_damp_a2", "scf_damp_a3",
         "mid_thr10", "mid_thr15", "mid_thr20",
         "v2r_no_drift", "v2_no_lag1_drift"]
sc_tf = ["midday_x0.7", "midday_x0.6", "scf_damp_a1",
         "split_drift_15", "split_drift_25", "split_drift_k7",
         "split15_mid0.7", "split25_mid0.7", "split15_scf1"]
sc_union = sorted(set(sc_dd) | set(sc_tf))
inv["8_spring_check"] = {
    "deep_dive_non_base": len(sc_dd),
    "test_fixes_non_base": len(sc_tf),
    "unique_union_non_base": len(sc_union),
    "names": sc_union,
}

# (i) Also check runs/research/sizing, v3_conf, v4 for context
sz_ev = ROOT / "runs/research/sizing/ev_k0.0195/summary.jsonl"
sz_v = sorted({json.loads(l)["variant"] for l in sz_ev.read_text().splitlines() if l.strip()}) if sz_ev.exists() else []
v3c_g = pd.read_csv(ROOT / "runs/research/v3_conf/grid.csv") if (ROOT / "runs/research/v3_conf/grid.csv").exists() else pd.DataFrame()
v3c_g2 = pd.read_csv(ROOT / "runs/research/v3_conf/grid2.csv") if (ROOT / "runs/research/v3_conf/grid2.csv").exists() else pd.DataFrame()
inv["9_other_sizing_and_v3conf_for_context"] = {
    "sizing_variants": len([x for x in sz_v if x != "base"]),
    "v3_conf_grid_rows": len(v3c_g),
    "v3_conf_grid2_rows": len(v3c_g2),
}

for k, v in inv.items():
    print(f"  {k}: {v}")

# Summaries
n_drift_shift_only = (
    inv["3_why_live_drift"]["live_bias_non_base"]
    + inv["4_drift_fix"]["hist_non_base"]
    + inv["5_why_live_hourly"]["non_base"]
    + inv["7_march_flip"]["live_non_base"]
    + 6  # spring_check split_drift_* + split*_* (6 drift variants in test_fixes)
)
n_all_drift_overlay = (
    inv["1_overlay"]["causal"]
    + inv["2_lag1"]["non_base"]
    + inv["3_why_live_drift"]["live_bias_non_base"]
    + inv["4_drift_fix"]["hist_non_base"]
    + inv["5_why_live_hourly"]["non_base"]
    + inv["6_lag1m"]["hist_non_base"]
    + inv["7_march_flip"]["live_non_base"]
    + inv["8_spring_check"]["unique_union_non_base"]
)
print(f"\nTOTALS:")
print(f"  Drift-shift / hourly-block-drift variants alone (drift + drift_fix + hourly + march_flip + spring split): {n_drift_shift_only}")
print(f"  All drift + lag-1/overlay/midday S-hat variants (studies 1..8, non-base): {n_all_drift_overlay}")
print(f"  (Excluding live_bias diagnostic script & duplicate e_noshift/v2r_no_drift): ~{n_all_drift_overlay - 8}")
