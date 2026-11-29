"""Read-only live progress analysis: leaderboard gap phases + our per-hour decomposition.
Usage: python analyze.py /tmp/sfl   (dir with pnl.jsonl, leaderboard.jsonl copied from VM)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

D = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sfl")
P = {}
for l in open(D / "pnl.jsonl"):
    r = json.loads(l); P[r["day"]] = r          # last revision wins
rows = []
for d, r in P.items():
    for h in r["hours"]:
        sp = h["realised"] - h["da"]; s = 1 if h["side"] == "buy" else -1
        rows.append(dict(day=d, strat=r["strategy"], hour=int(h["hour"]), side=h["side"], mw=h["mw"],
                         filled=h["filled"], sp=sp, pnl=h["pnl"], right=np.sign(sp) == s))
H = pd.DataFrame(rows)
H["fill"] = H.filled / H.mw
H["oracle"] = 20 * H.sp.abs()                 # 20 MW perfect side + full fill
H["miss_unfilled_right"] = np.where(H.right, (H.mw - H.filled) * H.sp.abs(), 0)
H["loss_wrong_filled"] = np.where(~H.right, H.filled * H.sp.abs(), 0)

def phase(d):
    if d < "2025-02-13": return "a 01-05..02-12 v2 (lead)"
    if d < "2025-02-27": return "b 02-13..02-26 v2 (Mix +69k)"
    if d < "2025-03-29": return "c 02-27..03-28 v2/v2rb (+15k)"
    if d < "2025-04-29": return "d 03-29..04-28 v2rs"
    return "e 04-29.. v2rs+solar"
H["phase"] = H.day.map(phase)
H = H[H.day >= "2025-01-05"]
g = H.groupby("phase")
out = pd.DataFrame({
    "days": g.day.nunique(), "pnl/d": g.pnl.sum() / g.day.nunique(), "oracle/d": g.oracle.sum() / g.day.nunique(),
    "capture": g.pnl.sum() / g.oracle.sum(), "hit": g.right.mean(),
    "buy_share": g.side.apply(lambda s: (s == "buy").mean()),
    "fill_buy": H[H.side == "buy"].groupby("phase").fill.mean(), "fill_sell": H[H.side == "sell"].groupby("phase").fill.mean(),
    "miss_unfilled_right/d": g.miss_unfilled_right.sum() / g.day.nunique(),
    "loss_wrong_filled/d": g.loss_wrong_filled.sum() / g.day.nunique(),
    "mean_sp": g.sp.mean(),
})
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(out.round(2).to_string())
# per side/right within v2rs phases
R = H[H.phase.str[0].isin(["d", "e"])]
print("\nv2rs side x right: n, fill, pnl/d")
print(R.groupby(["phase", "side", "right"]).agg(n=("pnl", "size"), fill=("fill", "mean"), pnl=("pnl", "sum")).round(2).to_string())
print("\nv2rs by hour (d+e): pnl, hit, fill, buy share, mean sp")
print(R.groupby("hour").agg(pnl=("pnl", "sum"), hit=("right", "mean"), fill=("fill", "mean"),
      buy=("side", lambda s: (s == "buy").mean()), sp=("sp", "mean"), miss=("miss_unfilled_right", "sum")).round(2).T.to_string())
# big-|spread| days
Dd = H.groupby("day").agg(pnl=("pnl", "sum"), sp=("sp", "mean"), absp=("sp", lambda x: x.abs().mean()), hit=("right", "mean"),
                          fill=("fill", "mean"), oracle=("oracle", "sum"), miss=("miss_unfilled_right", "sum"), wrong=("loss_wrong_filled", "sum"))
Dd["phase"] = Dd.index.map(phase)
Dd["big"] = Dd.absp > Dd.absp.quantile(0.75)
print("\nbig-|spread| (top quartile) vs rest, by phase: pnl/d, capture")
print(Dd.groupby(["phase", "big"]).apply(lambda x: pd.Series(dict(n=len(x), pnl=x.pnl.mean(), cap=x.pnl.sum() / x.oracle.sum(),
      miss=x.miss.mean(), wrong=x.wrong.mean()))).round(2).to_string())
# leaderboard phases
L = [json.loads(l) for l in open(D / "leaderboard.jsonl")]
def get(r, n):
    if n == "us": return r["pnl_eur"]
    return {k: p for _, k, p in r["top5"]}.get(n, np.nan)
print("\nleaderboard checkpoints (k EUR): us, Mixstars, Els")
for a in ["2025-02-02", "2025-02-13", "2025-02-27", "2025-03-23", "2025-04-17", "2025-04-29", "2025-05-03"]:
    r = [x for x in L if x["as_of"][:10] == a]
    if r: r = r[-1]; print(a, *[round(get(r, n) / 1e3, 1) for n in ["us", "Mixstars", "Els Quantre Fantàstics"]])
