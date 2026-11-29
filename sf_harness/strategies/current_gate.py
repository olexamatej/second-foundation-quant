"""Single-mechanism live replay of the deployed wind-level selector."""
from sf_harness.strategies.wind_tail import FuelControl

class CurrentWindLevel(FuelControl):
    name = "current_wind_level"
    use_deployed_selector = True
    DEFAULTS = {"wind_level": False}
