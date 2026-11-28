"""Run the harness on the archive with gate-known nuclear return exposure."""

from dataclasses import replace

import numpy as np

from sf_harness import cli, problems
from sf_harness.problems.market import TIME, MarketProblem
from sf_harness.strategies.v2rb_replay import SPREAD
from sf_harness.strategies.nuclear_returns import NUCLEAR_MW, archive_nuclear_returns

MARKET = "market_archive_nuclear_returns"
FORECAST = "spread_archive_nuclear_returns"


class NuclearMarket(MarketProblem):
    def load_split(self, zone):
        split = super().load_split(zone)
        exposure = archive_nuclear_returns()

        def add_exposure(frame):
            return frame.assign(**{NUCLEAR_MW: frame[TIME].map(exposure)})

        return replace(
            split, train_df=add_exposure(split.train_df), test_df=add_exposure(split.test_df),
            feature_cols=[*split.feature_cols, NUCLEAR_MW],
        )

    def score(self, split, predictions):
        result = super().score(split, predictions)
        exposed = split.test_df[NUCLEAR_MW].gt(0).to_numpy().reshape(-1, 24).any(axis=1)
        return replace(
            result, regimes=["Nuclear return" if active else "No nuclear return" for active in exposed],
        )


class NuclearSpread(NuclearMarket):
    metric_name = "spread_MAE_EUR_per_MWh"
    higher_is_better = False

    def score(self, split, predictions):
        no_orders = np.zeros((len(split.test_df), 32, 2))
        panel = super().score(split, no_orders)
        rows = split.test_df
        exposed = rows[NUCLEAR_MW].gt(0)
        errors = predictions[exposed] - rows.loc[exposed, SPREAD].to_numpy()
        if not np.isfinite(errors).all():
            raise ValueError("Missing forecast during a nuclear outage return")
        days = rows.loc[exposed, TIME].dt.strftime("%Y-%m-%d")
        daily = days.to_frame("day").assign(error=np.abs(errors)).groupby("day")["error"].mean()
        return replace(
            panel, metric_name=self.metric_name, higher_is_better=False,
            period_ids=daily.index.tolist(), period_scores=daily.to_numpy(), regimes=None,
            extra_metrics={"exposed_hours": float(exposed.sum()), "hourly_bias": float(errors.mean())},
        )


if __name__ == "__main__":
    fallback = cli.get_problem
    custom = {MARKET: NuclearMarket(MARKET, 20.0), FORECAST: NuclearSpread(FORECAST, 20.0)}
    problems.MARKET_CAPS.update(dict.fromkeys(custom))
    cli.get_problem = lambda name: custom[name] if name in custom else fallback(name)
    raise SystemExit(cli.main())
