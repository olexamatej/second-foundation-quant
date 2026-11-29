"""Single-mechanism replay of the current parent with solar geometry enabled."""
from sf_harness.strategies.wind_tail import FuelControl

class SolarOn(FuelControl):
    name = "wind_tail_solar_on"
    use_solar = True
    DEFAULTS = {"solar_geometry": False}
