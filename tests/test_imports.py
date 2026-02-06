"""
Basic tests for the Luft Weather Station application.

Ensures all modules are importable and that the config is valid.
"""


def test_import_app():
    from luft_weather_station.application import LuftWeatherStationApplication
    assert LuftWeatherStationApplication


def test_config():
    from luft_weather_station.app_config import LuftWeatherStationConfig

    config = LuftWeatherStationConfig()
    assert isinstance(config.to_dict(), dict)


def test_state():
    from luft_weather_station.app_state import DeviceState
    state = DeviceState("test_device")
    assert state.state == "disconnected"
    assert state.device_name == "test_device"


def test_umb_driver_import():
    from luft_weather_station.umb_driver import UMBDriver, UMBDummyDriver
    assert UMBDriver
    assert UMBDummyDriver


def test_umb_crc():
    from luft_weather_station.umb_driver import _crc16
    # CRC of empty data should return a known value
    result = _crc16(b"")
    assert isinstance(result, int)
    assert 0 <= result <= 0xFFFF


def test_umb_dummy_driver():
    from luft_weather_station.umb_driver import UMBDummyDriver

    driver = UMBDummyDriver(device_id=1)
    assert not driver.is_connected

    driver.connect()
    assert driver.is_connected

    # Read a temperature channel
    value = driver.read_channel(100)
    assert isinstance(value, float)
    assert 0 <= value <= 100

    driver.disconnect()
    assert not driver.is_connected
