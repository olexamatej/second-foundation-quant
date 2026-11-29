"""Check recorded live provider vintages against a pinned cohort of opening briefs."""

from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.market_index import connect

START, STOP = "2025-08-29", "2025-09-27"
ROUND_DIGEST = "c16550e11245b2f19c3c87aa2f79a899d30191d6ea159bc74e58177c2b3541c5"
PROVIDERS = tuple(f"forecaster_{i}" for i in range(1, 5))
HOUR = pd.Timedelta(hours=1)


def locations():
    scratch = Path(os.environ.get("SCRATCHDIR", "/tmp"))
    spool = Path(os.environ.get("SF_META_SPOOL", Path.home() / "eval-hub-spool")) / "market_db"
    roots = [harness_home() / "data", Path.home() / "second-foundation-quant/data", spool, scratch, Path("/tmp")]
    candidates = [Path(os.environ["SF_MARKET_DB"])] if os.environ.get("SF_MARKET_DB") else []
    candidates += [spool/"live.sqlite3", scratch/"live_cached.sqlite3", roots[0]/"market_index/live.sqlite3"]
    db = next(p for p in candidates if p.is_file())
    return db, list(dict.fromkeys(p.resolve() for p in roots if p.is_dir()))


def cohort(db):
    game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()[0]
    records = db.execute(
        "SELECT b.delivery_day,b.round_id,b.history_revision,r.data_version,b.gate_utc,b.first_seen_utc,b.payload_json "
        "FROM briefs b JOIN games g USING(game_id,history_revision) JOIN releases r ON r.id=("
        "SELECT max(v.id) FROM releases v WHERE v.game_id=b.game_id AND v.history_revision=b.history_revision "
        "AND v.delivery_day=b.delivery_day) AND r.source_round_id=b.round_id "
        "WHERE b.game_id=? AND b.delivery_day>=? AND b.delivery_day<? AND r.available AND r.complete "
        "AND r.voided_by IS NULL ORDER BY b.delivery_day", (game, START, STOP)).fetchall()
    payload = [list(r)[:4] for r in records]
    digest = hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()
    if digest != ROUND_DIGEST:
        raise ValueError(f"Runner cohort differs from pinned public rounds ({len(records)} days, {digest})")
    return records, game


def feed_sources(roots, records, game):
    dates = {r["delivery_day"] for r in records}
    sources = defaultdict(list)
    parquet_rows = defaultdict(list)
    seen_files = set()

    def read_file(path):
        path = path.resolve()
        if path in seen_files or not path.is_file():
            return
        seen_files.add(path)
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            return
        if "game" in data and data["game"] != game:
            return
        days = data.get("days")
        if isinstance(days, dict):
            for day in sorted(dates.intersection(days)):
                if isinstance(days[day], dict):
                    sources[day].append(days[day])
        else:
            day = path.stem[-10:]
            if day in dates:
                sources[day].append(data)

    entries = []
    if os.environ.get("SF_WIND_LIVE_FEEDS"):
        entries.append(Path(os.environ["SF_WIND_LIVE_FEEDS"]))
    def related(name):
        name = name.lower()
        return any(t in name for t in ("wind", "vintage", "feed", "forecast", "sfrefit2"))

    # Some runners stage partitioned live data instead of the research JSON cache.
    # Stay inside project data. Historical training, scoring zones and bot logs are out of scope.
    visited = set()
    for root in roots:
        if root.name != "data":
            continue
        print("Staged project data directories", sorted(p.name for p in root.iterdir()
              if p.is_dir() and not p.name.startswith(".") and not any(
                  s in p.name.lower() for s in ("holdout","select"))))
        for base, folders, files in os.walk(root, followlinks=False):
            folders[:] = [n for n in folders if not n.startswith(".") and n.lower() not in
                          ("history","historical","runs","artifacts","orders","receipts") and
                          not any(s in n.lower() for s in ("holdout","select"))]
            for name in files:
                p = Path(base) / name
                rel = p.relative_to(root)
                if any(s in str(rel).lower() for s in ("holdout","select")) or not related(str(rel)):
                    continue
                if p.resolve() in visited or p.suffix not in (".parquet",".json",".jsonl",".sqlite3"):
                    continue
                visited.add(p.resolve())
                if p.suffix == ".json" and (p.stem[-10:] in dates or not any(c.isdigit() for c in p.stem)):
                    entries.append(p)
                elif p.suffix == ".parquet":
                    import pyarrow.parquet as pq
                    table = pq.ParquetFile(p)
                    required = ["technology","forecaster","value_date_utc","create_date_utc","value_mw"]
                    if not set(required).issubset(table.schema_arrow.names):
                        continue
                    for batch in table.iter_batches(columns=required):
                        rows = batch.to_pandas()
                        day = pd.to_datetime(rows.value_date_utc,utc=True).dt.strftime("%Y-%m-%d")
                        live = rows[(rows.technology=="wind") & day.isin(dates)]
                        for date, group in live.groupby(day.loc[live.index]):
                            parquet_rows[date].extend(group.to_dict("records"))
        print("Relevant staged data files", len(visited), sorted(p.name for p in visited)[:16])
    for root in roots:
        folders = [root]
        if root.name == "data":
            folders += [root / "market_index", root / "live"]
        for folder in folders:
            if folder.is_dir():
                entries.extend(p for p in folder.iterdir() if related(p.name) and
                               not any(k in p.name.lower() for k in ("select","holdout")))
    for p in sorted(set(entries)):
        if p.is_dir():
            for day in sorted(dates):
                for stem in ("feeds_", "forecasts_", "wind_feeds_", "wind_forecasts_"):
                    read_file(p / f"{stem}{day}.json")
            # Paths only, no access to other jobs, partitions or outcomes.
            if p.name in ("sfrefit2","forecasts","live_feeds","wind_feeds","vintages"):
                names = sorted(q.name for q in p.iterdir()
                               if q.suffix in (".json",".parquet",".sqlite3") and
                               ("2025-08" in q.name or "2025-09" in q.name))
                print("Relevant cache", p.name, len(names), names[:2])
        elif p.suffix == ".json" and (p.resolve() in visited or "feed" in p.stem.lower() or "forecast" in p.stem.lower()):
            if not any(c.isdigit() for c in p.stem) or p.stem[-10:] in dates:
                read_file(p)
        if p.name in ("sfrefit2","sfstage1") or p.suffix in (".parquet",".sqlite3",".json"):
            print("Staged data candidate", p.name)
    for date, rows in parquet_rows.items():
        sources[date].append({"rows":rows})
    print("Local forecast JSON files read", len(seen_files), "dates represented", len(sources))
    return sources


def hourly_coverage(payload, brief, day, gate, capture, rid, embedded):
    rows = payload.get("fc", payload.get("forecasts", payload.get("rows", [])))
    if not isinstance(rows, list):
        return np.zeros((24, 3), bool)
    values = defaultdict(set)
    provenance = set()
    exact_capture = (str(payload.get("round_id", "")) == rid and payload.get("first_seen_utc") is not None
                     and pd.Timestamp(payload["first_seen_utc"]) <= capture)
    for row in rows:
        if row.get("technology") != "wind" or row.get("forecaster") not in PROVIDERS:
            continue
        start = pd.Timestamp(row["value_date_utc"])
        issued = pd.Timestamp(row["create_date_utc"])
        lead = (gate-issued) / HOUR
        if lead not in (1,9) or start.normalize()!=day or start != start.floor("15min"):
            continue
        key = (start.hour, int(lead), row["forecaster"], start.minute)
        value = float(row["value_mw"]) if row.get("value_mw") is not None else np.nan
        if np.isfinite(value):
            values[key].add(value)
            if embedded or exact_capture:
                provenance.add(key)
    outlook = {pd.Timestamp(o["delivery_utc"]):o for o in brief.get("outlook", [])}
    result = np.zeros((24,3), bool)
    for h in range(24):
        keys = [(h,l,p,m) for p in PROVIDERS for l in (1,9) for m in (0,15,30,45)]
        if not all(len(values[k])==1 for k in keys):
            continue
        result[h,0] = True
        out = outlook.get(day+h*HOUR, {})
        if all(abs(np.mean([next(iter(values[h,1,p,m])) for m in (0,15,30,45)]) -
                   float(out.get("wind_"+p,np.nan))) <= .1 for p in PROVIDERS):
            result[h,1] = True
            result[h,2] = all(k in provenance for k in keys)
    return result


class RequiredHours:
    name = "complete_wind_vintage_requirement"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return np.ones(len(split.test_df))


class WindVintageCoverage:
    name = "wind_vintage_coverage"
    metric_name = "verified_hours_per_day"
    higher_is_better = True

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        path, roots = locations()
        with connect(path) as db:
            db.execute("BEGIN")
            records, game = cohort(db)
            names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            print("Wind/forecast/feed tables in staged index:",
                  [n for n in names if any(k in n.lower() for k in ("wind","forecast","feed","vintage"))])
        sources = feed_sources(roots, records, game)
        frames = []
        for rec in records:
            date = rec["delivery_day"]
            day = pd.Timestamp(date, tz="UTC")
            brief = json.loads(rec["payload_json"])
            gate, cap = pd.Timestamp(rec["gate_utc"]), pd.Timestamp(rec["first_seen_utc"])
            candidates = [(p, False) for p in sources[date]]
            candidates.append(({"fc":brief.get("_forecasts",[])}, True))
            coverage = np.zeros((24,3), bool)
            for payload, embedded in candidates:
                coverage |= hourly_coverage(payload, brief, day, gate, cap, rec["round_id"], embedded)
            frame = pd.DataFrame(coverage.astype(float), columns=["complete_pair","outlook_match","verified"])
            frame["time"] = pd.date_range(day,periods=24,freq="h")
            frames.append(frame)
        test = pd.concat(frames,ignore_index=True)
        return DatasetSplit(zone, test.iloc[:0].copy(), test, "verified", "time", [])

    def score(self, split, y_pred):
        frame = split.test_df
        days = frame.time.iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        counts = frame[["complete_pair","outlook_match","verified"]].to_numpy()
        metrics = {c+"_hours":float(frame[c].sum()) for c in ("complete_pair","outlook_match","verified")}
        fingerprint = compute_data_fingerprint(self.name,"dev",days,counts,{"rounds":ROUND_DIGEST})
        return EvaluationOutput(self.metric_name,True,days,(frame.verified.to_numpy()*y_pred).reshape(-1,24).sum(1),
                                fingerprint,extra_metrics=metrics)
