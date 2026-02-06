"""
Basic tests for an application.

This ensures all modules are importable and that the config is valid.
"""

def test_import_app():
    from luft_weather_station.application import LuftWeatherStationApplication
    assert LuftWeatherStationApplication

def test_config():
    from luft_weather_station.app_config import LuftWeatherStationConfig

    config = LuftWeatherStationConfig()
    assert isinstance(config.to_dict(), dict)

def test_ui():
    from luft_weather_station.app_ui import LuftWeatherStationUI
    assert LuftWeatherStationUI

def test_state():
    from luft_weather_station.app_state import LuftWeatherStationState
    assert LuftWeatherStationState