from pydoover.docker import run_app

from .application import LuftWeatherStationApplication
from .app_config import LuftWeatherStationConfig

def main():
    """
    Run the application.
    """
    run_app(LuftWeatherStationApplication(config=LuftWeatherStationConfig()))
