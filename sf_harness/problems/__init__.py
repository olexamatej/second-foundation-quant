"""Problem registry: maps CLI problem names to Problem adapters."""

from __future__ import annotations

from sf_harness.core import Problem
from sf_harness.problems.auction_sim import AuctionSimProblem


MARKET_CAPS = {"market_archive": 180.0, "market_archive_20": 20.0, "market_live": None}
SOLAR_PANELS = ("solar_archive", "solar_archive_year", "solar_live")
WIND_PANELS = ("wind_archive_year", "wind_live")
DA_PRICE_PANELS = ("da_price_archive", "da_price_live", "da_price_live_fresh")
FUEL_MARKET_PANELS = ("fuel_market_live", "fuel_market_live_fresh")
FUEL_ATTRIBUTION_PANELS = ("fuel_attribution_live", "fuel_attribution_live_fresh")
FUEL_ARCHIVE_PANEL = "fuel_market_archive_full"


def list_problems() -> list[str]:
    return sorted((
        "auction_sim", *MARKET_CAPS, *SOLAR_PANELS, *WIND_PANELS,
        *DA_PRICE_PANELS, *FUEL_MARKET_PANELS, *FUEL_ATTRIBUTION_PANELS, FUEL_ARCHIVE_PANEL,
    ))


def get_problem(name: str) -> Problem:
    if name == "auction_sim":
        return AuctionSimProblem()
    if name in MARKET_CAPS:
        from sf_harness.problems.market import MarketProblem

        return MarketProblem(name, MARKET_CAPS[name])
    if name in SOLAR_PANELS:
        from sf_harness.problems.solar import SolarProblem

        return SolarProblem(name)
    if name in WIND_PANELS:
        from sf_harness.problems.solar import RenewableProblem

        return RenewableProblem(name, "wind")
    if name in DA_PRICE_PANELS:
        from sf_harness.problems.da_price import DayAheadPriceProblem

        return DayAheadPriceProblem(name)
    if name in FUEL_MARKET_PANELS:
        from sf_harness.problems.da_price import FuelMarketProblem

        return FuelMarketProblem(name)
    if name in FUEL_ATTRIBUTION_PANELS:
        from sf_harness.problems.fuel_attribution import FuelAttributionProblem

        return FuelAttributionProblem(name)
    if name == FUEL_ARCHIVE_PANEL:
        from sf_harness.problems.fuel_archive import FuelArchiveProblem

        return FuelArchiveProblem(name)
    raise KeyError(f"Unknown problem '{name}'. Available: {', '.join(list_problems())}")
