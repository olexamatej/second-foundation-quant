"""Re-clear accepted summer books with a solar correction to their limit prices."""

import argparse
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from bot.features import SPREAD_PER_MW
from research.grid_model import trading
from research.grid_model.panel import _read, _released_day
from research.grid_model.spread_veto import _ActualBookReplay, _actual_actions, _actual_orders
from research.summer_solar.bias import BiasOrders
from research.summer_solar.evaluate import INPUTS, load_live
from research.summer_solar.forecast import CAPACITY, MIN_DAYLIGHT, TARGET, forecast
from sf_harness.evaluator import run_evaluation
from sf_harness.stats import verdict_tag

EXCHANGE_LIMITS = ["price_floor", "price_cap", "buy_cap", "sell_cap"]
WINDOWS = {"60mw": ("2025-07-31", "2026-10-01"),
           "180mw": ("2027-04-01", "2027-10-01"),
           "late_180mw": ("2027-07-01", "2027-10-01")}


class PriceShift:
    name = "summer_solar_price_shift"
    DEFAULTS = {"shift": False}

    def __init__(self, orders, flag="reliability"):
        self.orders = orders
        self.flag = flag
        if flag != "reliability":
            self.name = f"{self.name}_{flag}"

    def fit_predict(self, split, params):
        frame = split.test_df
        book = frame[self.orders].to_numpy(dtype=float, copy=True).reshape(len(frame), -1, 3)
        if params["shift"] or getattr(self, "ORACLE", False):
            history = pd.concat([split.train_df, frame]).sort_index()
            mean = forecast(history, {})
            solar_hat = history[TARGET].to_numpy(float) if getattr(self, "ORACLE", False) else forecast(
                history, {self.flag: True})
            active = history.index.month.isin(range(4, 10)) & (mean >= MIN_DAYLIGHT * history[CAPACITY])
            shift = np.where(active, np.clip((solar_hat - mean) * SPREAD_PER_MW["solar"], -12, 12), 0.0)
            correction = pd.Series(shift, index=history.index).loc[frame.index].to_numpy()
            prices = book[:, :, 1]
            new_prices = np.round(np.clip(prices + correction[:, None],
                                         frame["price_floor"].to_numpy()[:, None],
                                         frame["price_cap"].to_numpy()[:, None]), 2)
            prices[book[:, :, 2] > 0] = new_prices[book[:, :, 2] > 0]
        return book


class PerfectSolar(PriceShift):
    name = "summer_solar_price_shift_oracle"
    ORACLE = True


class Replay(_ActualBookReplay):
    def load_split(self, zone):
        split = super().load_split(zone)
        features = [*INPUTS, *EXCHANGE_LIMITS, trading._COUNT]
        features.extend(name for name in split.test_df if name.startswith("order_"))
        return replace(split, feature_cols=features, target_col=TARGET)

    def score(self, split, predictions):
        frame = split.test_df
        for side, cap in ((1, "buy_cap"), (-1, "sell_cap")):
            active = (predictions[:, :, 0] == side) & (predictions[:, :, 2] > 0)
            volumes = np.where(active, predictions[:, :, 2], 0.0).sum(axis=1)
            if (volumes > frame[cap].to_numpy() + 1e-9).any():
                raise ValueError(f"Submitted volume exceeds {cap}")
            if (active.sum(axis=1) > frame[trading._COUNT].to_numpy()).any():
                raise ValueError(f"Submitted order count exceeds the limit for {cap}")
        return super().score(split, predictions)


def prepare(root, live):
    sources = {}
    for path in sorted(root.rglob("*-curves.json.gz")):
        sources.setdefault(path.name[:10], []).append(path.parent)

    replays, books, predictors, excluded = {}, {}, [], Counter()
    official_paths = sorted(path for path in root.rglob("*.json.gz")
                            if len(path.name) == 18 and (path.parent.name == "official"
                                                       or path.parent.name.startswith("r2-official-")))
    tried = set()
    for official_path in official_paths:
        day = pd.Timestamp(official_path.name[:10], tz="UTC")
        day_id = str(day.date())
        if day in replays or day_id not in sources:
            continue
        rows = live.loc[day:day + pd.Timedelta(hours=23)].copy()
        if len(rows) != 24:
            continue
        raw = _read(official_path)
        limits = raw["brief"]["order_constraints"]
        buy_cap = float(limits["max_buy_mw_per_product"])
        required_cap = 60 if day.year < 2027 else 180
        if day.month not in range(4, 10) or buy_cap != required_cap:
            continue
        tried.add(day)
        try:
            market = _read_market(raw, rows.index)
            rows = rows.join(market)
            rows["buy_cap"] = buy_cap
            rows["sell_cap"] = float(limits["max_sell_mw_per_product"])
            rows["price_floor"] = float(limits["price_floor_eur_mwh"])
            rows["price_cap"] = float(limits["price_cap_eur_mwh"])
            rows[trading._COUNT] = limits.get(trading._COUNT) or 1
            for feeds in sources[day_id]:
                payload = _read(feeds / f"{day_id}-curves.json.gz")
                release = _released_day(payload["days"], day)
                if release["source_round_id"] != raw["release"]["source_round_id"]:
                    continue
                try:
                    audit, replay = trading._audit_day(day, rows, raw, feeds, {})
                except (OSError, KeyError, TypeError, ValueError) as error:
                    excluded[type(error).__name__] += 1
                    continue
                if replay is not None:
                    _, book = _actual_orders(rows, replay, official_path.parent)
                    books[day_id], replays[day] = book, replay
                    predictors.append(rows)
                    break
                excluded[str(audit.get("reason", "parity")).split(":")[0]] += 1
        except (KeyError, TypeError, ValueError) as error:
            excluded[type(error).__name__] += 1

    test = pd.concat(predictors).sort_index()
    plan, fields = _actual_actions(test, books)
    print("Receipt and curve pairing", len(replays), "of", len(tried),
          "candidate days, failures", dict(excluded), flush=True)
    return test.join(plan), fields, replays


def _read_market(raw, index):
    from sf_harness.problems.round2_official import _product_rows, _team_positions

    market = _product_rows(raw["market"], "delivery_start", index)
    spread = np.array([row["spread_eur_mwh"] for row in market], dtype=float)
    return pd.DataFrame({"da": [row["day_ahead_price_eur_mwh"] for row in market],
                         "settlement": [row["settlement_price_eur_mwh"] for row in market],
                         "team_mwh": _team_positions(raw, index, spread)}, index=index)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--captures", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--flag", choices=("reliability", "shape", "bias", "bias_combo"), default="reliability")
    parser.add_argument("--fresh-stop", help="Exclusive UTC cutoff for an April–September 2028 replay")
    args = parser.parse_args()

    if args.fresh_stop and not "2028-04-01" < args.fresh_stop <= "2028-10-01":
        parser.error("Fresh stop must be after April 1 and by October 1, 2028")
    live = load_live(args.database, args.fresh_stop or "2027-10-01")
    test, fields, replays = prepare(args.captures, live)
    windows = {"2028_180mw": ("2028-04-01", args.fresh_stop)} if args.fresh_stop else WINDOWS
    for window, (start, stop) in windows.items():
        rows = test.loc[(test.index >= start) & (test.index < stop)].copy()
        # Use complete gate/target history for each simulation. Interleaved
        # known-at-gate history and settled outcomes stay inside the test tape.
        history = live.loc[live.index < rows.index[0]]
        tape = live.loc[(live.index >= rows.index[0]) & (live.index <= rows.index[-1])]
        tape = tape.groupby(tape.index.normalize()).filter(lambda day: len(day) == 24)
        book_fields = [*fields, *EXCHANGE_LIMITS, trading._COUNT]
        tape = tape.join(rows[book_fields])
        tape[book_fields] = tape[book_fields].fillna(0.0)
        tape[trading._TIME] = tape.index
        history = history.assign(**{trading._TIME: history.index})
        scored = {day: replays[day] for day in rows.index.normalize().unique()}
        cache = {}
        for impact in (0.0087, 0.02, 0.028):
            label = f"summer_solar_{window}_k{impact:g}"
            problem = Replay(history, tape, scored, label, impact, False, cache, True)
            strategy = (BiasOrders(fields, args.flag == "bias_combo") if args.flag.startswith("bias")
                        else PriceShift(fields, args.flag))
            base, _ = run_evaluation(problem, strategy, runs_dir=args.runs_dir, note="summer-solar:accepted")
            params = ({"bias": True, "anomaly": args.flag == "bias_combo"}
                      if args.flag.startswith("bias") else {"shift": True})
            variants = [(strategy, params)]
            if impact == 0.02 and args.flag == "reliability":
                variants.append((PerfectSolar(fields), {}))
            for policy, params in variants:
                candidate, _ = run_evaluation(problem, policy, params=params, baseline_run_id=base.run_id,
                                              runs_dir=args.runs_dir, note="summer-solar:price-shift")
                delta = pd.Series(np.subtract(candidate.period_scores, base.period_scores),
                                  index=candidate.period_ids)
                monthly = delta.groupby(delta.index.str[:7]).mean()
                gate = candidate.gate
                print(f"RUN {candidate.run_id} vs {base.run_id} | {label} | {policy.name} | days={len(delta)}",
                      f"| ex5={delta.sort_values().iloc[:-5].mean():+.2f} | months={monthly.round(2).to_dict()}")
                print(f"GATE[dev]: {'PASS' if gate['passed'] else 'FAIL'} | {verdict_tag(gate)}"
                      f" | raw_Δ={gate['raw_delta']:+.2f} | trimmed_Δ={gate['trimmed_delta']:+.2f}"
                      f" | boot_p5={gate['bootstrap_p5']:+.2f} | risk_adj_Δ={gate['risk_adj_gain']:+.2f}")
                print(f"VERDICT: t={gate['t_stat']:.2f} vs req={gate['z_required']:.2f}"
                      f" | shrink_Δ={gate['shrink_delta']:+.2f} (tried #{gate['n_tried']})"
                      f" | MDE={gate['mde']:.2f}", flush=True)


if __name__ == "__main__":
    main()
