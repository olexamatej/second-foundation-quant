import json, os, sys, time
from pathlib import Path
ROOT = Path("/home/dev/projects/personal/second-foundation-quant"); sys.path.insert(0, str(ROOT))
from bot import run
from bot.run import GameClient, URL
key = Path(os.path.expanduser("~/.config/sf-hackathon/api_key")).read_text().strip()
bp = Path("/tmp/sf_blend/brief.json")
if not bp.exists():
    with GameClient(URL, key, timeout=5.0, max_retries=1, max_retry_delay=1.0) as c:
        st = c.get_game_status(); time.sleep(2.1)
        b = c.get_round_brief(st["current_round"]["id"])
    bp.write_text(json.dumps(b, default=str))
brief = json.loads(bp.read_text())
from datetime import datetime
brief["products"] = [datetime.fromisoformat(p) for p in brief["products"]]
print(brief.get("delivery_day"), brief["order_constraints"], len(brief["products"]))
spreads = run.merge_pnl_log(run.load_history(ROOT / "data" / "history"))
from bot import strategy as S
print(S.NAME); S.warm()
for blend in (False, True):
    S.RHAT_BLEND = blend
    t = time.monotonic(); o = S.decide(brief, spreads); dt = time.monotonic() - t
    cl = run.clip(o, brief["order_constraints"], set(brief["products"]))
    by = {}
    for x in o:
        by.setdefault(x["delivery_utc"], []).append(x)
    cross = sum(1 for p, xs in by.items() if any(a["side"] == "buy" for a in xs) and any(a["side"] == "sell" for a in xs)
                and max(a["price_eur_mwh"] for a in xs if a["side"] == "buy") >= min(a["price_eur_mwh"] for a in xs if a["side"] == "sell"))
    nmax = max((sum(1 for a in xs if a["side"] == s) for xs in by.values() for s in ("buy", "sell")), default=0)
    capmax = max((sum(a["volume_mw"] for a in xs if a["side"] == s) for xs in by.values() for s in ("buy", "sell")), default=0)
    lost = sum(x["volume_mw"] for x in o) - sum(c.volume_mw for c in cl)
    print(f"blend={blend} {dt:.2f}s orders={len(o)} clipped={len(cl)} lostMW={lost:.3f} crossing_products={cross} max/side={nmax} maxMW/side={capmax:.1f}")
    for p in list(by)[:24:6]:
        print("  ", p, sorted((a["side"], a["price_eur_mwh"], round(a["volume_mw"], 2)) for a in by[p]))
