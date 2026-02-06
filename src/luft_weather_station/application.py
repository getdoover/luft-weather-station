"""
Luft Weather Station Application.

Communicates with Lufft weather stations over RS485 serial using the UMB
(Universal Measurement Bus) binary protocol. Polls configured measurement
channels and publishes readings via doover tags. Supports multiple devices
per doovit.
"""

import json
import logging
import time
from datetime import datetime, timezone

from pydoover.docker import Application

from .app_config import LuftWeatherStationConfig
from .app_state import DeviceState
from .umb_driver import UMBDriver, UMBDummyDriver, UMBError, UMBTimeoutError, UMBStatusError

log = logging.getLogger(__name__)


class DeviceContext:
    """
    Holds the runtime state for a single configured UMB device,
    including its driver instance and state machine.
    """

    def __init__(self, name: str, driver: UMBDriver | UMBDummyDriver, state: DeviceState, channels: list):
        self.name = name
        self.driver = driver
        self.state = state
        self.channels = channels  # List of dicts: [{"number": int, "name": str, "unit": str}, ...]


class LuftWeatherStationApplication(Application):
    config: LuftWeatherStationConfig

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.devices: list[DeviceContext] = []

    @property
    def loop_target_period(self) -> float:
        """Match loop period to configured poll interval."""
        try:
            interval = self.config.poll_interval_seconds.value
            if interval and interval > 0:
                return interval
        except Exception:
            pass
        return 10  # Default 10 seconds

    async def setup(self):
        """Initialize device drivers and state machines from configuration."""
        log.info("Setting up Luft Weather Station application")

        if not self.config.devices.elements:
            log.warning("No devices configured - nothing to poll")
            return

        for device_elem in self.config.devices.elements:
            # Access device config via attribute names (Object uses __getattr__)
            # Names are transformed: "Device Name" -> "device_name", "Serial Port" -> "serial_port", etc.
            device_name = device_elem.device_name.value or "unknown"
            serial_port = device_elem.serial_port.value or ""
            baud_rate = device_elem.baud_rate.value or 19200
            device_id = device_elem.device_id.value or 1

            # Parse channel configurations from the nested array
            channels = []
            if device_elem.channels.elements:
                for ch_elem in device_elem.channels.elements:
                    channels.append({
                        "number": ch_elem.channel_number.value,
                        "name": ch_elem.channel_name.value or f"channel_{ch_elem.channel_number.value}",
                        "unit": ch_elem.unit.value or "",
                    })

            if not channels:
                log.warning(f"Device '{device_name}' has no channels configured, skipping")
                continue

            # Create driver instance
            if serial_port:
                driver = UMBDriver(
                    port=serial_port,
                    baud_rate=baud_rate,
                    device_id=device_id,
                )
            else:
                log.info(f"No serial port for device '{device_name}', using dummy driver")
                driver = UMBDummyDriver(
                    port=serial_port,
                    baud_rate=baud_rate,
                    device_id=device_id,
                )

            # Create state machine
            state = DeviceState(device_name)

            ctx = DeviceContext(
                name=device_name,
                driver=driver,
                state=state,
                channels=channels,
            )
            self.devices.append(ctx)

            log.info(
                f"Configured device '{device_name}' on {serial_port or '(dummy)'} "
                f"(id={device_id}, baud={baud_rate}, channels={len(channels)})"
            )

        log.info(f"Setup complete: {len(self.devices)} device(s) configured")

    async def main_loop(self):
        """
        Main polling loop. For each configured device:
        1. If disconnected, attempt to connect
        2. If connected (polling state), read all configured channels
        3. Update tags with readings and status
        4. Optionally publish to a doover data channel
        """
        for device in self.devices:
            try:
                await self._process_device(device)
            except Exception as e:
                log.exception(f"Unexpected error processing device '{device.name}': {e}")
                device.state.set_error(str(e))
                try:
                    await device.state.poll_error()
                except Exception:
                    pass

    async def _process_device(self, device: DeviceContext):
        """Process a single device based on its current state."""
        state = device.state.state

        if state == "disconnected":
            await self._connect_device(device)

        elif state == "connecting":
            # Should transition via timeout; nothing to do here
            pass

        elif state == "polling":
            await self._poll_device(device)

        elif state == "error":
            # State machine will auto-transition to disconnected via timeout
            # Update status tag while waiting
            await self.set_tag(f"{device.name}_status", "error")
            await self.set_tag(f"{device.name}_error", device.state.last_error or "Unknown error")

    async def _connect_device(self, device: DeviceContext):
        """Attempt to connect to a device's serial port."""
        await device.state.connect()

        try:
            device.driver.connect()
            await device.state.connected()
            await self.set_tag(f"{device.name}_status", "connected")
            log.info(f"Successfully connected to device '{device.name}'")
        except UMBError as e:
            log.error(f"Failed to connect to device '{device.name}': {e}")
            device.state.set_error(str(e))
            await device.state.connection_failed()
            await self.set_tag(f"{device.name}_status", "connection_failed")
            await self.set_tag(f"{device.name}_error", str(e))

    async def _poll_device(self, device: DeviceContext):
        """Poll all configured channels for a connected device."""
        readings = {}
        errors = []
        now = datetime.now(timezone.utc).isoformat()

        for channel in device.channels:
            ch_number = channel["number"]
            ch_name = channel["name"]
            ch_unit = channel["unit"]

            try:
                value = device.driver.read_channel(ch_number)

                if value is not None:
                    readings[ch_name] = value
                    tag_name = f"{device.name}_{ch_name}"
                    await self.set_tag(tag_name, value)

                    log.debug(
                        f"[{device.name}] Channel {ch_number} ({ch_name}): "
                        f"{value}{' ' + ch_unit if ch_unit else ''}"
                    )
                else:
                    log.warning(f"[{device.name}] Channel {ch_number} ({ch_name}): no value returned")

            except UMBStatusError as e:
                log.warning(f"[{device.name}] Channel {ch_number} ({ch_name}): {e}")
                errors.append(f"{ch_name}: {e.status_text}")

            except (UMBTimeoutError, UMBError) as e:
                log.error(f"[{device.name}] Channel {ch_number} ({ch_name}): {e}")
                errors.append(f"{ch_name}: {e}")
                # Communication error - transition to error state
                device.state.set_error(str(e))
                device.driver.disconnect()
                await device.state.poll_error()
                await self.set_tag(f"{device.name}_status", "error")
                await self.set_tag(f"{device.name}_error", str(e))
                return  # Stop polling this device

        # All channels polled successfully (or with channel-level status errors)
        if readings:
            device.state.set_last_read(now)
            await self.set_tag(f"{device.name}_status", "polling")
            await self.set_tag(f"{device.name}_last_read_at", now)

            # Optionally publish to a doover data channel
            if self.config.publish_to_channel.value:
                channel_name = self.config.channel_name.value or "weather_data"
                publish_data = {
                    "device": device.name,
                    "timestamp": now,
                    "readings": readings,
                }
                if errors:
                    publish_data["errors"] = errors

                try:
                    await self.device_agent.publish_to_channel_async(
                        channel_name,
                        json.dumps(publish_data),
                    )
                except Exception as e:
                    log.warning(f"[{device.name}] Failed to publish to channel '{channel_name}': {e}")

            log.info(
                f"[{device.name}] Polled {len(readings)} channel(s) successfully"
                + (f", {len(errors)} channel error(s)" if errors else "")
            )
        elif errors:
            log.warning(f"[{device.name}] All channels returned errors")
            await self.set_tag(f"{device.name}_status", "channel_errors")
            await self.set_tag(f"{device.name}_error", "; ".join(errors))
