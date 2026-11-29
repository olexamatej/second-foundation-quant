"""Run the Nova v3 study on official opening briefs and receipt-verified curves."""

from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.grid_model.panel import _read, _released_day
from research.grid_model.execution import reclear_hour
from research.grid_model.trading import _audit_day
from sf_harness import cli, problems
from sf_harness.core import EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.live_market import Gate, PRICE, SETTLEMENT
from sf_harness.problems.round2_official import Round2Official

IMPACTS = (0.0087, 0.02, 0.028)
R3_START = pd.Timestamp("2026-11-23", tz="UTC")
R3_CONFIRM = pd.Timestamp("2027-01-22", tz="UTC")
R3_STOP = pd.Timestamp("2027-02-24", tz="UTC")
DAY = pd.Timedelta(days=1)


def gate_rows(path, key, raw, gate):
    payload = _read(path)
    if (payload["game_id"], payload.get("history_revision", 0)) != (raw["game"], raw["revision"]):
        raise ValueError(f"Forecast or notice revision mismatch in {path}")
    return [row for row in payload["rows"] if pd.Timestamp(row[key]) <= gate]


@cache
def load_panel(round_name):
    official_dir = Path(os.environ["SF_NOVA_OFFICIAL"])
    feeds = Path(os.environ["SF_NOVA_FEEDS"])
    official = Round2Official()
    with patch.dict(os.environ, {"SF_ROUND2_OFFICIAL": str(official_dir)}):
        split = official.load_split("dev")
    frame = split.test_df
    expected_cap = 60 if round_name == "r2" else 180
    start = frame.delivery_utc.iloc[0] if round_name == "r2" else pd.Timestamp(
        os.environ.get("SF_NOVA_R3_START", R3_CONFIRM.date().isoformat()), tz="UTC",
    )
    stop = R3_START if round_name == "r2" else pd.Timestamp(
        os.environ.get("SF_NOVA_R3_STOP", R3_STOP.date().isoformat()), tz="UTC",
    )
    if round_name == "r3" and not R3_START <= start < stop <= pd.Timestamp(official.snapshot["manifest"]["stop"], tz="UTC"):
        raise ValueError("Round 3 window must fall within the official snapshot and start at or after Round 3")
    warm_start = start if round_name == "r2" else R3_START - 60 * DAY
    frame = frame.loc[frame.delivery_utc.ge(warm_start) & frame.delivery_utc.lt(stop)].reset_index(drop=True)
    replays, feed_digests, exclusions = {}, {}, {}
    notice_files = {pd.Timestamp(path.name[:10], tz="UTC"): path for path in feeds.glob("*-notices.json.gz")}
    for i in range(0, len(frame), 24):
        day = frame.at[i, "delivery_utc"]
        stamp = day.date().isoformat()
        raw = _read(official_dir / f"{stamp}.json.gz")
        context = frame.at[i, "gate"]
        gate = pd.Timestamp(context.brief["simulated_gate_at"])
        forecast_path = feeds / f"{stamp}-forecasts.json.gz"
        if forecast_path.is_file():
            forecasts = gate_rows(forecast_path, "create_date_utc", raw, gate)
            notice_paths = [path for date, path in notice_files.items() if day - 3 * DAY <= date <= day]
            notices = {(row["event_id"], row["version"]): row for path in notice_paths
                       for row in gate_rows(path, "published_utc", raw, gate)
                       if pd.Timestamp(row["start_utc"]) < day + DAY and pd.Timestamp(row["end_utc"]) > day - DAY}
            brief = dict(context.brief, _forecasts=forecasts, _notices=list(notices.values()))
            frame.at[i, "gate"] = Gate(brief, context.spreads)
            feed_digests[stamp] = sha256(json.dumps([forecasts, list(notices.values())], sort_keys=True).encode()).hexdigest()
        rows = frame.iloc[i:i + 24]
        if day < start or not rows[["buy_cap", "sell_cap"]].eq(expected_cap).all().all():
            continue
        curve_path = feeds / f"{stamp}-curves.json.gz"
        if not curve_path.is_file():
            exclusions[stamp] = "missing auction curves"
            continue
        try:
            curves = _read(curve_path)
            release = _released_day(curves["days"], day)
            if release["source_round_id"] != raw["release"]["source_round_id"]:
                raise ValueError("auction curves and official release have different round IDs")
            market = rows.set_index("delivery_utc").rename(columns={PRICE: "da", SETTLEMENT: "settlement"})
            audit, replay = _audit_day(day, market, raw, feeds, {})
        except (ValueError, KeyError, FileNotFoundError) as error:
            exclusions[stamp] = str(error)
            continue
        if replay is None:
            exclusions[stamp] = audit["reason"]
        else:
            replays[stamp] = replay
    warm = frame.loc[frame.delivery_utc.lt(start)].iloc[::24][["delivery_utc", "gate"]]
    test = frame.loc[frame.delivery_utc.ge(start)].reset_index(drop=True)
    if not replays:
        raise ValueError(f"No complete {round_name} curve days passed receipt parity")
    snapshot = {"official": official.snapshot, "gate_feeds": feed_digests,
                "missing_or_unpaired_days": exclusions}
    print(f"{round_name}: {len(replays)} complete days from {min(replays)} to {max(replays)}, "
          f"{len(exclusions)} days excluded", flush=True)
    return replace(split, train_df=warm, test_df=test), replays, snapshot


class NovaCurveReplay(Round2Official):
    def __init__(self, round_name):
        self.round_name = round_name
        self.name = f"nova_v3_{round_name}"
        self.clears = {}

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Nova curve replay is dev only")
        split, self.replays, self.snapshot = load_panel(self.round_name)
        return split

    def score(self, split, actions):
        if actions.ndim != 3 or actions.shape[0] != len(split.test_df) or actions.shape[2] != 3:
            raise ValueError("Expected an hourly (side, limit, MW) order array")
        if not np.isfinite(actions).all():
            raise ValueError("Order array contains nonfinite values")
        periods, daily, hourly, fills, dates, hashes = [], [], [], [], [], []
        for offset, time in enumerate(split.test_df.delivery_utc.iloc[::24]):
            stamp = time.date().isoformat()
            replay = self.replays.get(stamp)
            if replay is None:
                continue
            prices, energy = [], []
            book = actions[offset * 24:(offset + 1) * 24]
            for hour, (curve, accepted, orders) in enumerate(zip(replay.curves, replay.old_orders, book, strict=True)):
                key = (stamp, hour, orders.tobytes())
                if key not in self.clears:
                    new = [{"side": "buy" if side == 1 else "sell", "price_eur_mwh": price, "volume_mw": volume}
                           for side, price, volume in orders if volume > 0]
                    self.clears[key] = reclear_hour(curve, accepted, new)
                price, net = self.clears[key]
                prices.append(price)
                energy.append(net)
            prices, energy = np.array(prices), np.array(energy)
            same_tick = np.isclose(prices, replay.da, rtol=0, atol=0.000050001)
            prices[same_tick] = replay.da[same_tick]
            rt = replay.settlement[:, None] - (energy - replay.actual_mwh)[:, None] * np.array(IMPACTS)
            pnl = np.where(energy[:, None] == 0, 0, energy[:, None] * (rt - prices[:, None]))
            if not np.isfinite(pnl).all():
                raise ValueError(f"Nonfinite replay PnL on {stamp}")
            periods.append(stamp)
            hashes.append(replay.fingerprint)
            daily.append(pnl.sum(axis=0))
            hourly.extend(pnl[:, 1])
            fills.extend(energy)
            dates.extend(t.isoformat() for t in pd.date_range(time, periods=24, freq="h"))
        daily = np.asarray(daily)
        fingerprint = compute_data_fingerprint(self.name, split.zone, periods, None,
                                               {"snapshot": self.snapshot, "curves": hashes})
        return EvaluationOutput(
            self.metric_name, True, periods, daily[:, 1], fingerprint, timestamps=dates,
            regimes=["weekend" if pd.Timestamp(day).day_of_week >= 5 else "weekday" for day in periods],
            extra_metrics={"paired_hours": len(hourly), "unpaired_days": len(self.snapshot["missing_or_unpaired_days"])},
            hourly_results={"pnl_eur": hourly, "net_energy_mwh": fills,
                            **{f"daily_pnl_K_{k:g}": daily[:, i].tolist() for i, k in enumerate(IMPACTS)}},
        )


def main():
    registry = problems._build_registry
    adapters = {problem.name: problem for problem in map(NovaCurveReplay, ("r2", "r3"))}
    with patch.object(problems, "_build_registry", side_effect=lambda: {**registry(), **adapters}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
