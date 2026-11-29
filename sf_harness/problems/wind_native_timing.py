"""Dev-only physical wind attribution on matched opening briefs and settled live releases."""

import hashlib
import json
import os
import shutil
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from bot.features import PROVIDERS
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.market_index import connect
from sf_harness.problems.live_market import load_replay

START, STOP = date(2025, 8, 29), date(2025, 9, 27)
TIME = "delivery_utc"
FEATURES = ["blend", "native", "ramp", "minimum", "maximum", "extras", "morning", "capture"]
WIND = list(v2.TARGETS).index("wind")


def matched_rows(gate, brief_capture, release):
    brief = gate.brief
    day = strategy_v2.day_frame(brief, gate.spreads)
    if day is None:
        return None
    day = v2.with_da_view(day)
    times = pd.DatetimeIndex(day[TIME])
    if not times.equals(pd.date_range(times[0].normalize(), periods=24, freq="h")):
        return None
    label = json.loads(release["payload_json"])["realised_fundamentals"]
    actual = {pd.Timestamp(h["delivery_start"]): h["wind_mw"] for h in label
              if h.get("realised_available") and h.get("wind_mw") is not None}
    if not all(t in actual for t in times):
        return None
    extras = all(col in day and day[col].notna().all() for col in v2.EXTRA_COLS)
    cutoff = min(strategy_v2._gate(brief).value, int(v2.training_arrays()["t"].max()) + 1)
    model = v2.fitted(cutoff, extras, strategy_v2.LAM)
    matrix = v2.imbalance_features(day, extras)[model["I_names"]].to_numpy(float)
    native = 1000 * v1.ridge_predict(model["imb"][WIND], matrix)
    provider = day[[f"wind_{p}" for p in PROVIDERS]].to_numpy(float)
    blend = day["wind_da"].to_numpy(float)
    if not np.isfinite(np.column_stack((native, provider, blend))).all():
        return None
    spreads = gate.spreads.dropna(subset=["spread"])[TIME]
    prior = times[0] - pd.Timedelta(days=1)
    morning = spreads[(spreads >= prior) & (spreads < prior + pd.Timedelta(hours=12))].nunique() >= 10
    return pd.DataFrame({TIME: times, "native": native, "blend": blend, "ramp": np.gradient(blend),
                         "minimum": provider.min(1), "maximum": provider.max(1), "morning": morning,
                         "extras": extras, "capture": pd.Timestamp(brief_capture),
                         "gate_time": strategy_v2._gate(brief),
                         "release_seen": pd.Timestamp(release["first_seen_utc"]),
                         "actual": [actual[t] for t in times]})


class WindNativeTiming:
    name = "wind_native_timing"
    metric_name = "daily_shape_MSE_MW2"
    higher_is_better = False

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        root = harness_home()
        spool = Path(os.environ.get("SF_META_SPOOL", Path.home() / "eval-hub-spool"))
        scratch = Path(os.environ.get("SCRATCHDIR", "/tmp"))
        sources = [Path(os.environ["SF_MARKET_DB"])] if os.environ.get("SF_MARKET_DB") else []
        sources.extend([spool / "market_db/live.sqlite3", scratch / "live_cached.sqlite3",
                        root / "data/market_index/live.sqlite3"])
        source = next((p for p in sources if p.is_file()), None)
        if source is None:
            raise FileNotFoundError("No staged market snapshot at any documented worker location")
        # The frontend atomically replaces the spool snapshot. Pin one inode for both reads.
        db_path = Path.cwd() / "wind_native_job_snapshot.sqlite3"
        try:
            os.link(source, db_path)
        except OSError:
            shutil.copyfile(source, db_path)
        history = Path(os.environ.get("SF_LIVE_REPLAY_HISTORY", root / "data/history"))
        warm, scored, snap = load_replay(db_path, history, START, STOP)
        versions = {rid: ver for rid, _, ver in snap["rounds"]}
        ready = {}
        with connect(db_path) as db:
            db.execute("BEGIN")
            captures = {r["delivery_day"]: r for r in db.execute(
                "SELECT delivery_day,round_id,first_seen_utc,gate_utc FROM briefs WHERE game_id=? "
                "AND history_revision=? AND delivery_day < ? ORDER BY id", (snap["game"], snap["revision"], str(STOP)))}
            # Use the latest registered revision for each day. A late correction delays eligibility.
            for r in db.execute(
                "SELECT r.* FROM releases r JOIN (SELECT delivery_day, MAX(id) id FROM releases "
                "WHERE game_id=? AND history_revision=? AND delivery_day<? GROUP BY delivery_day) v ON r.id=v.id "
                "WHERE r.available AND r.complete AND r.voided_by IS NULL", (snap["game"], snap["revision"], str(STOP))):
                rid = r["source_round_id"]
                b = captures.get(r["delivery_day"])
                if b and rid == b["round_id"] and (r["delivery_day"] < str(START) or
                                                    (rid in versions and r["data_version"] == versions[rid])):
                    ready[r["delivery_day"]] = (b, r)
        frames = [[], []]
        for group, gates in zip(frames, (warm["gate"], scored["gate"].iloc[::24])):
            for g in gates:
                key = str(g.brief["delivery_day"])
                if key not in ready:
                    continue
                b, r = ready[key]
                if pd.Timestamp(b["gate_utc"]) != strategy_v2._gate(g.brief):
                    continue
                frame = matched_rows(g, b["first_seen_utc"], r)
                if frame is not None:
                    group.append(frame)
        if not all(frames):
            raise ValueError(f"Missing matched rows: warm days={len(frames[0])}, scored days={len(frames[1])}")
        train, test = (pd.concat(group, ignore_index=True) for group in frames)
        if len(test) != 29 * 24:
            raise ValueError(f"Scored coverage {len(test)} hours; require the pinned 696-hour panel")
        digest = hashlib.sha256()
        for frame in (train, test):
            digest.update(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes())
        self.panel = dict(rounds=snap["rounds"], revision=snap["revision"], archive=v2._archive().name,
                          rows=digest.hexdigest())
        return DatasetSplit("dev", train, test, "actual", TIME, FEATURES + ["gate_time"])

    def score(self, split, y_pred):
        d = split.test_df
        actual, blend, ramp = [d[c].to_numpy(float).reshape(-1, 24) for c in ("actual", "blend", "ramp")]
        predicted = y_pred.reshape(-1, 24)
        error = actual - blend - predicted
        daily = error.mean(1)
        shape = error - daily[:, None]
        steep = abs(ramp) >= np.quantile(abs(ramp), 0.75, axis=1)[:, None]
        above = actual > d.maximum.to_numpy().reshape(-1, 24)
        below = actual < d.minimum.to_numpy().reshape(-1, 24)
        metrics = {"bias_MW": daily.mean(), "level_RMS_MW": np.sqrt(np.mean(daily**2)),
                   "shape_RMS_MW": np.sqrt(np.mean(shape**2)), "overall_MAE_MW": np.abs(error).mean(),
                   "extras_days": d.extras.sum()/24, "morning_days": d.morning.sum()/24}
        for name, mask in {"steep_up": steep & (ramp > 0), "steep_down": steep & (ramp < 0),
                           "flat": abs(ramp) <= np.quantile(abs(ramp), .25, axis=1)[:, None],
                           "above": above, "below": below, "inside": ~(above | below),
                           "steep_outside": steep & (above | below)}.items():
            metrics[name + "_hours"] = mask.sum()
            metrics[name + "_days"] = mask.any(1).sum()
            if mask.any():
                metrics[name + "_shape_MSE"] = np.mean(shape[mask]**2)
        for name, extreme in (("up", np.argmax), ("down", np.argmin)):
            forecast_hour = extreme(np.diff(blend + predicted, axis=1), axis=1)
            actual_hour = extreme(np.diff(actual, axis=1), axis=1)
            metrics[name + "_ramp_timing_MAE_h"] = np.abs(forecast_hour - actual_hour).mean()
        periods = d[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        return EvaluationOutput(self.metric_name, False, periods, np.mean(shape**2, axis=1),
                                compute_data_fingerprint(self.name, "dev", periods, actual, self.panel),
                                extra_metrics={k: float(v) for k, v in metrics.items()},
                                y_true=(actual-blend).ravel(), y_pred=predicted.ravel(),
                                timestamps=d[TIME].astype(str).tolist())
