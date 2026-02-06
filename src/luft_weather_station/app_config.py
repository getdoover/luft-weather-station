"""
Configuration schema for Luft Weather Station app.

Defines the user-configurable parameters for connecting to Lufft UMB
weather station devices over RS485 serial.
"""

from pathlib import Path

from pydoover import config


class LuftWeatherStationConfig(config.Schema):
    def __init__(self):
        # Define the channel object structure
        channel = config.Object("Channel", description="A UMB measurement channel to poll")
        channel.add_elements(
            config.Integer(
                "Channel Number",
                description="UMB channel number (e.g. 100 for temperature)",
            ),
            config.String(
                "Channel Name",
                description="Measurement name for tagging (e.g. 'temperature')",
            ),
            config.String(
                "Unit",
                description="Display unit (e.g. 'deg_C', 'hPa', 'pct_RH')",
                default="",
            ),
        )

        # Define the channels array using the channel object as element type
        channels_array = config.Array(
            "Channels",
            description="UMB measurement channels to poll on this device",
            element=channel,
        )

        # Define the device object structure
        device = config.Object("Device", description="A Lufft UMB weather station device")
        device.add_elements(
            config.String(
                "Device Name",
                description="Human-readable name for this device (used in tag prefixes, e.g. 'station_1')",
            ),
            config.String(
                "Serial Port",
                description="Serial port path (e.g. '/dev/ttyUSB0')",
            ),
            config.Integer(
                "Baud Rate",
                description="Serial baud rate (UMB default is 19200)",
                default=19200,
            ),
            config.Integer(
                "Device ID",
                description="UMB device address (1-65535)",
                default=1,
            ),
            channels_array,
        )

        # Devices array - each element is a Lufft UMB device to poll
        self.devices = config.Array(
            "Devices",
            description="List of Lufft UMB weather station devices to poll",
            element=device,
        )

        # Global polling settings
        self.poll_interval_seconds = config.Number(
            "Poll Interval Seconds",
            description="Seconds between polling cycles for all devices",
            default=10.0,
        )

        self.publish_to_channel = config.Boolean(
            "Publish to Channel",
            description="Also publish readings to a doover data channel for streaming/logging",
            default=False,
        )

        self.channel_name = config.String(
            "Data Channel Name",
            description="Doover channel name for publishing (if publish_to_channel is true)",
            default="weather_data",
        )


def export():
    """Export configuration schema to doover_config.json."""
    LuftWeatherStationConfig().export(
        Path(__file__).parents[2] / "doover_config.json",
        "luft_weather_station",
    )


if __name__ == "__main__":
    export()
