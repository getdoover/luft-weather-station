"""
Simulator for the Luft Weather Station app.

Sets fake weather data tags that mimic what a real UMB weather station
would produce, allowing local testing without real serial hardware.
"""

import random
from datetime import datetime, timezone

from pydoover.docker import Application, run_app
from pydoover.config import Schema


class WeatherSimulator(Application):
    """Simulates weather station data by publishing randomized readings as tags."""

    loop_target_period = 10  # Match default poll interval

    async def setup(self):
        pass

    async def main_loop(self):
        now = datetime.now(timezone.utc).isoformat()

        # Simulate station_1 readings (typical Lufft WS series values)
        await self.set_tag("station_1_temperature", round(random.uniform(15.0, 35.0), 2))
        await self.set_tag("station_1_humidity", round(random.uniform(30.0, 90.0), 2))
        await self.set_tag("station_1_pressure", round(random.uniform(990.0, 1030.0), 2))
        await self.set_tag("station_1_wind_speed", round(random.uniform(0.0, 25.0), 2))
        await self.set_tag("station_1_wind_direction", round(random.uniform(0.0, 360.0), 1))
        await self.set_tag("station_1_precipitation", round(random.uniform(0.0, 5.0), 2))
        await self.set_tag("station_1_status", "polling")
        await self.set_tag("station_1_last_read_at", now)


def main():
    """Run the weather simulator application."""
    run_app(WeatherSimulator(config=Schema()))


if __name__ == "__main__":
    main()
