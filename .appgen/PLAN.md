# Build Plan

## App Summary
- Name: luft-weather-station
- Type: docker
- Description: Docker device app that communicates with Lufft weather stations over RS485 serial using the UMB (Universal Measurement Bus) binary protocol, polling configured measurement channels and publishing readings via doover tags. Supports multiple devices per doovit.

## External Integration
- Service: Lufft UMB Protocol (Universal Measurement Bus) over RS485 serial
- Documentation: https://www.lufft.com/download/manual-lufft-umb-protocol-en/
- Authentication: N/A (direct serial/RS485 hardware protocol, no API keys)
- Reference implementation: https://github.com/Tasm-Devil/lufft-python (MIT, single-file UMB driver)

## Data Flow
- Inputs: UMB binary responses from Lufft weather station(s) over RS485 serial connection(s). Each device is polled for configured measurement channels (temperature, humidity, wind speed, wind direction, pressure, precipitation, etc.)
- Processing: For each configured device, open serial connection, iterate over configured UMB channels, send online data query (command 0x23/35), parse typed response (float/int/etc.), map channel number to a human-readable measurement name, and accumulate readings. Handle connection errors and device timeouts gracefully.
- Outputs: Doover tags per device per measurement (e.g. `device_1_temperature`, `device_1_humidity`), plus aggregate status tags (`device_1_status`, `device_1_last_read_at`). Optionally publish raw channel data to a doover channel for logging/streaming.

## Configuration Schema
| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `devices` | Array of Object | yes | - | List of Lufft UMB devices to poll |
| `devices[].name` | String | yes | - | Human-readable name for this device (used in tag prefixes, e.g. "station_1") |
| `devices[].serial_port` | String | yes | - | Serial port path (e.g. "/dev/ttyUSB0") |
| `devices[].baud_rate` | Integer | no | 19200 | Serial baud rate (UMB default is 19200) |
| `devices[].device_id` | Integer | no | 1 | UMB device address (1-65535) |
| `devices[].channels` | Array of Object | yes | - | UMB channels to poll on this device |
| `devices[].channels[].number` | Integer | yes | - | UMB channel number (e.g. 100 for temperature) |
| `devices[].channels[].name` | String | yes | - | Measurement name for tagging (e.g. "temperature") |
| `devices[].channels[].unit` | String | no | "" | Display unit (e.g. "°C", "hPa", "%RH") |
| `poll_interval_seconds` | Number | no | 10 | Seconds between polling cycles |
| `publish_to_channel` | Boolean | no | false | Also publish readings to a doover data channel for streaming/logging |
| `channel_name` | String | no | "weather_data" | Doover channel name for publishing (if publish_to_channel is true) |

## UI Elements

No UI elements (has_ui is false). All data is exposed via doover tags.

## Documentation Chunks

### Required Chunks
- `config-schema.md` - Configuration types and patterns (Array, Object, nested structures)
- `docker-application.md` - Application class structure (setup, main_loop, lifecycle)
- `docker-project.md` - Entry point and Dockerfile

### Recommended Chunks
- `tags-channels.md` - Tag read/write patterns and channel publishing for streaming data
- `docker-advanced.md` - Error recovery patterns, throttling, and data aggregation
- `doover-config.md` - Application metadata and depends_on configuration

### Discovery Keywords
serial, RS485, UMB, weather, temperature, humidity, wind, pressure, precipitation, poll, channel, sensor, device, connection, timeout, CRC, binary protocol

## Implementation Notes

### UMB Protocol Implementation
- Implement a self-contained UMB driver class (`umb_driver.py`) rather than depending on the external `lufft-python` library (it is not on PyPI and is a single file). The driver should handle:
  - Frame assembly: SOH (0x01) + VERSION (0x10) + TO_ADDR + TO_CLASS (0x70) + FROM_ADDR + FROM_CLASS (0xF0) + LEN + STX (0x02) + CMD + CMD_VER + PAYLOAD + ETX (0x03) + CRC16 + EOT (0x04)
  - CRC-16 calculation (reflected, init 0xFFFF, poly 0x8408)
  - Online data query command (cmd=0x23, ver=0x10, payload=channel_number as 2-byte LE)
  - Response parsing: extract status byte, data type code, and typed value (float, int, etc.)
  - Data type codes: 16=u8, 17=s8, 18=u16, 19=s16, 20=u32, 21=s32, 22=float32, 23=float64
  - Status code handling: 0=success, 16-54=various errors
  - Serial timeout and retry logic

### UMB Channel Number Ranges (Lufft Standard)
- 100-199: Temperature measurements (e.g. 100 = air temperature in °C)
- 200-299: Humidity measurements (e.g. 200 = relative humidity in %RH)
- 300-399: Pressure measurements (e.g. 300 = air pressure in hPa)
- 400-499: Velocity / wind speed (e.g. 460 = wind speed in m/s)
- 500-599: Direction / wind direction (e.g. 580 = wind direction in degrees)
- 600-699: Metric values (e.g. precipitation amount, visibility)
- 700-799: Logic conditions
- 800-899: Relative values (e.g. salt concentration)

### Serial Communication
- Default parameters: 19200 baud, 8N1 (8 data bits, no parity, 1 stop bit)
- Requires `pyserial` package for serial port access
- USB-to-RS485 adapters typically appear as `/dev/ttyUSB0`, `/dev/ttyUSB1`, etc.
- Must handle serial port open/close gracefully, including reconnection on failure

### External Packages Needed
- `pyserial` - Serial port communication (add to pyproject.toml dependencies)

### Application Architecture
- `umb_driver.py` - UMB protocol implementation (frame builder, CRC, serial I/O, response parser)
- `application.py` - Main application class (iterates devices, polls channels, updates tags)
- `app_config.py` - Configuration schema (devices array with nested serial/channel config)
- `app_state.py` - State machine for each device connection (disconnected -> connecting -> polling -> error)

### State Machine (Per Device)
- States: `disconnected`, `connecting`, `polling`, `error`
- `disconnected` -> `connecting`: On startup or reconnect attempt
- `connecting` -> `polling`: Serial port opened successfully
- `polling` -> `error`: Communication failure / timeout / CRC error
- `error` -> `disconnected`: After configurable retry delay
- The app should track state per device and report it via tags

### Tag Naming Convention
- `{device_name}_{measurement_name}` for values (e.g. `station_1_temperature`)
- `{device_name}_status` for device connection status
- `{device_name}_last_read_at` for last successful read timestamp
- `{device_name}_error` for last error message (if any)

### Main Loop Strategy
- `loop_target_period` should match `poll_interval_seconds` from config (default 10s)
- Each loop iteration: for each device, if connected, poll all configured channels and update tags
- If a device is in error state, attempt reconnection based on retry timing
- Use try/except per device so one failing device does not block others

### doover_config.json Updates
- `depends_on` should remain empty (no platform_interface or modbus_interface needed; serial access is direct via pyserial)
- Config schema will be auto-generated from `app_config.py` via `export-config` command

### Simulator Strategy
- Create a simulator that sets fake weather data tags (random temperature, humidity, etc.)
- The simulator does not need real serial hardware
- Alternatively, implement a `UMBDummyDriver` class (like the reference library's `WS_UMB_dummy`) that returns simulated values
