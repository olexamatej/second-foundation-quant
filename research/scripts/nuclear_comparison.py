"""Compare the frozen nuclear anchor and upstream spread overlay on one archive panel."""

from contextlib import contextmanager
from dataclasses import replace
from functools import cache
from io import BytesIO
from pathlib import Path
from subprocess import check_output
from tarfile import open as tar_open
from tempfile import TemporaryDirectory
from unittest.mock import patch

UPSTREAM = "d8beb44919a0be16d28f7c4953ea9ece4387cfde"
ROOT = Path(__file__).resolve().parents[2]
PANEL = "market_archive_nuclear_comparison_20"


@contextmanager
def upstream_bot():
    """Import a pinned bot checkout without changing the working tree."""
    import bot

    original = bot.__path__
    archive = check_output(["git", "archive", UPSTREAM, "bot"], cwd=ROOT)
    with TemporaryDirectory(prefix="sf-nuclear-benchmark-") as scratch:
        checkout = Path(scratch)
        with tar_open(fileobj=BytesIO(archive)) as files:
            files.extractall(checkout, filter="data")
        for directory in ("data", "kit"):
            (checkout / directory).symlink_to(ROOT / directory, target_is_directory=True)
        # Prefer every module from the pinned revision. Benchmark-only forecast
        # modules added since then come from the working checkout.
        bot.__path__ = [str(checkout / "bot"), *original]
        try:
            yield
        finally:
            bot.__path__ = original


# The harness imports the strategy by module path while the pinned bot is active.
if __name__ != "__main__":
    import numpy as np
    import pandas as pd

    from bot import _v2_core as v2, _v2r_core as v2r, strategy_v2, strategy_v2rs, thermal_merit, wind_level
    from research.scripts.nuclear_merit_eval import NuclearMeritReplay, exposed_hours
    from research.scripts.thermal_dispatch_eval import CHEAP_OFFERS, OUTAGE, nuclear_offer_inputs
    from sf_harness.problems.fuel_archive import FuelArchiveProblem
    from sf_harness.problems.market import TIME
    from sf_harness.strategies.v2rb_replay import V2RBReplay

    RETURNS = "returning_nuclear_gw"


    @cache
    def wind_price_offset(cutoff, extras, gate, providers, capacity):
        # Cache only gate-known data and the frozen archive fits across ablation runs.
        hours = pd.date_range(gate + pd.Timedelta(hours=12), periods=24, freq="h")
        day = pd.DataFrame(providers, columns=wind_level.PROVIDER_COLS)
        day = day.assign(delivery_utc=hours, wind_installed_mw=capacity)
        wind_offset = wind_level.level_adjustment_mw(day, cutoff, extras)
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        coefficients, _, scale = model["final"]
        return wind_offset * coefficients[-1] / scale[-1] * model["c"][wind_level.WIND + 1] / 1000


    class SharedBook(NuclearMeritReplay):
        """Archive v2rs + daily wind level, with optional nuclear changes."""

        def adjust_spread(self, split, params, day, spread, cutoff, extras):
            providers = tuple(day[wind_level.PROVIDER_COLS].itertuples(index=False, name=None))
            spread = spread + wind_price_offset(
                cutoff, extras, day["gate_utc"].iloc[0], providers, day["wind_installed_mw"].mean(),
            )
            if params["their_spread"] and day[RETURNS].gt(0).any():
                # The upstream archive fallback uses USE_EXTRAS for this fitted slope.
                spread = spread + day[RETURNS].to_numpy() * thermal_merit.fitted_slope(
                    cutoff, strategy_v2.USE_EXTRAS,
                )
            return spread


    class NuclearComparison:
        name = "nuclear_comparison"
        DEFAULTS = {"our_anchor": False, "their_spread": False}

        def fit_predict(self, split, params):
            common = {"hourly_da_bias": False, "their_spread": params["their_spread"]}
            with patch.object(strategy_v2, "ladder", strategy_v2rs.ladder):
                book = SharedBook()
                base = book.fit_predict(split, common | {"nuclear_merit_order": False})
                if not params["our_anchor"]:
                    return base
                amended = book.fit_predict(split, common | {"nuclear_merit_order": True})
            return np.where(exposed_hours(split)[:, None, None], amended, base)


    class NuclearComparisonBase(NuclearComparison):
        name = "nuclear_comparison_base"
        DEFAULTS = {}

        def fit_predict(self, split, params):
            with patch.object(strategy_v2, "ladder", strategy_v2rs.ladder):
                return SharedBook().fit_predict(
                    split, V2RBReplay.DEFAULTS | {"their_spread": False, "nuclear_merit_order": False},
                )


    class NuclearComparisonProblem(FuelArchiveProblem):
        def load_split(self, zone):
            split = super().load_split(zone)
            outage, offers = nuclear_offer_inputs()
            returns = thermal_merit.archive_nuc_series()

            def add_nuclear(frame):
                return frame.assign(**{
                    OUTAGE: frame[TIME].map(outage),
                    CHEAP_OFFERS: frame[TIME].map(offers),
                    RETURNS: frame[TIME].map(returns),
                })

            return replace(
                split, train_df=add_nuclear(split.train_df), test_df=add_nuclear(split.test_df),
                feature_cols=[*split.feature_cols, OUTAGE, RETURNS],
            )

        def score(self, split, predictions):
            result = super().score(split, predictions)
            rows = split.test_df
            returning = rows[RETURNS].gt(0).to_numpy().reshape(-1, 24).any(axis=1)
            anchor = exposed_hours(split).reshape(-1, 24).any(axis=1)
            recent = rows[TIME].iloc[::24].ge(pd.Timestamp("2024-10-01", tz="UTC"))
            regimes = [
                f"{'2024 Q4' if quarter else 'Earlier'} · "
                f"{'return' if ret else 'no return'} · {'anchor' if price else 'no anchor'}"
                for quarter, ret, price in zip(recent, returning, anchor)
            ]
            return replace(result, regimes=regimes)


def main():
    from sys import argv

    with upstream_bot():
        from bot import _v2_core as v2, _v2r_core as v2r, thermal_merit
        from sf_harness import cli, problems
        from research.scripts.nuclear_boundary_eval import PANEL as BOUNDARY_PANEL, NuclearBoundaryProblem
        from research.scripts.nuclear_buy_veto import ARCHIVE, LIVE, ArchiveVetoMarket, LiveVetoMarket
        from research.scripts.nuclear_comparison import NuclearComparisonProblem
        from research.scripts.nuclear_fill_eval import FILL_PANEL, NuclearFillMarket

        fallback = cli.get_problem
        panels = {
            PANEL: NuclearComparisonProblem, FILL_PANEL: NuclearFillMarket,
            ARCHIVE: ArchiveVetoMarket, LIVE: LiveVetoMarket, BOUNDARY_PANEL: NuclearBoundaryProblem,
        }
        problems.MARKET_CAPS.update(dict.fromkeys(panels, 20.0))
        cli.get_problem = lambda name: panels[name](name) if name in panels else fallback(name)
        with (
            patch.object(v2, "fitted", cache(v2.fitted.__wrapped__)),
            patch.object(v2r, "fitted", cache(v2r.fitted.__wrapped__)),
            patch.object(thermal_merit, "fitted_slope", cache(thermal_merit.fitted_slope.__wrapped__)),
        ):
            return cli.main(argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
