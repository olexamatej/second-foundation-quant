"""Live 2025 inputs from the GET caches: round data (/tmp/sfrefit/rd_*.json) + gate feeds (/tmp/sfrefit2/feeds_*.json)."""
import glob, json
from functools import lru_cache
from pathlib import Path
import pandas as pd

RD, FD = Path("/tmp/sfrefit"), Path("/tmp/sfrefit2")


@lru_cache(maxsize=1)
def round_data():
    """(outlook rows by day, market rows by hour, realised fundamentals by hour) over all rd caches."""
    out, mk, rf = {}, {}, {}
    for f in sorted(RD.glob("rd_*.json")):
        d = json.loads(f.read_text())
        for r in d["outlook"]:
            out[r["delivery_utc"][:19]] = r
        for r in d["market"]:
            mk[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = r
        for r in d["realised_fundamentals"]:
            rf[pd.Timestamp(r["delivery_start"]).tz_convert("UTC")] = r
    return out, mk, rf


def feeds(day: pd.Timestamp):
    p = FD / f"feeds_{day.date()}.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    return d["fc"], d["nt"]


def brief(day: pd.Timestamp) -> dict:
    out, _, _ = round_data()
    products = [day + pd.Timedelta(hours=h) for h in range(24)]
    rows = [out[str(p)[:19]] for p in products if str(p)[:19] in out]
    b = {"products": [p.isoformat() for p in products], "outlook": rows, "delivery_day": str(day.date())}
    f = feeds(day)
    if f:
        b["_forecasts"], b["_notices"] = f
    return b


def live_spreads() -> pd.DataFrame:
    _, mk, _ = round_data()
    rows = [{"delivery_utc": t, "spread": r["settlement_price_eur_mwh"] - r["day_ahead_price_eur_mwh"],
             "da": r["day_ahead_price_eur_mwh"]} for t, r in mk.items()
            if r.get("realised_available") and r.get("settlement_price_eur_mwh") is not None]
    return pd.DataFrame(rows).sort_values("delivery_utc", ignore_index=True)
