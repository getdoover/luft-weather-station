# Luft Weather Station

<img src="https://raw.githubusercontent.com/getdoover/luft-weather-station/main/icon.png" alt="App Icon" style="max-width: 100px;">

**Interface with Lufft weather station devices via UMB protocol using the doover tag system**

[![Version](https://img.shields.io/badge/version-0.1.0-blue.svg)](https://github.com/getdoover/luft-weather-station)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/getdoover/luft-weather-station/blob/main/LICENSE)

[Getting Started](#getting-started) | [Configuration](#configuration) | [Developer](https://github.com/getdoover/luft-weather-station/blob/main/DEVELOPMENT.md) | [Need Help?](#need-help)

<br/>

## Overview

The Luft Weather Station app enables doovit devices to communicate with Lufft weather stations over RS485 serial connections using the UMB (Universal Measurement Bus) binary protocol. It reads measurement data from configured channels on one or more weather station devices and publishes the readings as doover tags, making environmental data available across the doover platform.

Lufft weather stations are professional-grade meteorological instruments that expose a wide range of measurement channels including temperature, humidity, barometric pressure, wind speed, wind direction, and precipitation. This app handles the low-level UMB protocol communication, including frame assembly, CRC-16 verification, data type parsing, and automatic retry logic, so that weather data can be seamlessly integrated into doover workflows.

The app supports multiple devices per doovit, each with independently configured serial ports, device addresses, and measurement channels. A per-device state machine manages connection lifecycle, automatic reconnection after errors, and status reporting, ensuring robust operation in field deployments.

### Features

- **Multi-device support** - Poll multiple Lufft UMB weather stations from a single doovit, each with independent serial port and channel configuration
- **Full UMB protocol implementation** - Binary frame assembly, CRC-16 checksums, typed value parsing (uint8 through float64), and automatic retry on timeout or CRC errors
- **Per-device state machine** - Tracks connection lifecycle (disconnected, connecting, polling, error) with automatic reconnection after failures
- **Flexible channel configuration** - Configure any combination of UMB measurement channels per device (temperature, humidity, pressure, wind, precipitation, etc.)
- **Tag-based data publishing** - Each measurement is published as a named doover tag for use by other apps and dashboards
- **Optional data channel streaming** - Publish consolidated readings to a doover data channel for logging and streaming
- **Dummy driver for testing** - Built-in simulation driver generates realistic measurement values without requiring real hardware

<br/>

## Getting Started

### Prerequisites

1. A doovit device with one or more RS485 serial ports available
2. One or more Lufft UMB-compatible weather stations connected via RS485
3. Knowledge of the UMB device addresses and channel numbers for your stations (refer to the Lufft UMB protocol manual)

### Installation

Install the app onto your doovit through the Doover platform:

1. Navigate to your doovit in the Doover dashboard
2. Add the **Luft Weather Station** app from the app catalogue
3. Configure the device connections and channels (see [Configuration](#configuration) below)
4. Deploy the configuration to your doovit

### Quick Start

1. Add the app to your doovit
2. Configure at least one device with its serial port path (e.g. `/dev/ttyUSB0`) and UMB device address
3. Add the measurement channels you want to poll (e.g. channel 100 for temperature, 200 for humidity)
4. Deploy the configuration -- the app will begin polling automatically at the configured interval

<br/>

## Configuration

### Top-Level Settings

| Setting | Description | Default |
|---------|-------------|---------|
| **Devices** | List of Lufft UMB weather station devices to poll | *Required* |
| **Poll Interval Seconds** | Seconds between polling cycles for all devices | `10.0` |
| **Publish to Channel** | Also publish readings to a doover data channel for streaming/logging | `false` |
| **Data Channel Name** | Doover channel name for publishing (if Publish to Channel is true) | `"weather_data"` |

### Device Settings

Each device in the **Devices** array has the following settings:

| Setting | Description | Default |
|---------|-------------|---------|
| **Device Name** | Human-readable name for this device (used in tag prefixes, e.g. `station_1`) | *Required* |
| **Serial Port** | Serial port path (e.g. `/dev/ttyUSB0`) | *Required* |
| **Baud Rate** | Serial baud rate (UMB default is 19200) | `19200` |
| **Device ID** | UMB device address (1-65535) | `1` |
| **Channels** | UMB measurement channels to poll on this device | *Required* |

### Channel Settings

Each channel in the **Channels** array has the following settings:

| Setting | Description | Default |
|---------|-------------|---------|
| **Channel Number** | UMB channel number (e.g. 100 for temperature) | *Required* |
| **Channel Name** | Measurement name for tagging (e.g. `temperature`) | *Required* |
| **Unit** | Display unit (e.g. `deg_C`, `hPa`, `pct_RH`) | `""` |

### Example Configuration

```json
{
  "devices": [
    {
      "device_name": "station_1",
      "serial_port": "/dev/ttyUSB0",
      "baud_rate": 19200,
      "device_id": 1,
      "channels": [
        {
          "channel_number": 100,
          "channel_name": "temperature",
          "unit": "deg_C"
        },
        {
          "channel_number": 200,
          "channel_name": "humidity",
          "unit": "pct_RH"
        },
        {
          "channel_number": 300,
          "channel_name": "pressure",
          "unit": "hPa"
        },
        {
          "channel_number": 400,
          "channel_name": "wind_speed",
          "unit": "m_per_s"
        },
        {
          "channel_number": 500,
          "channel_name": "wind_direction",
          "unit": "deg"
        }
      ]
    }
  ],
  "poll_interval_seconds": 10.0,
  "publish_to_channel": false,
  "data_channel_name": "weather_data"
}
```

<br/>

## Tags

This app publishes the following tags for each configured device. All tag names are prefixed with the device's configured **Device Name** (e.g. `station_1`).

### Per-Device Status Tags

| Tag | Description |
|-----|-------------|
| **{device_name}_status** | Current device status: `connected`, `polling`, `error`, `connection_failed`, or `channel_errors` |
| **{device_name}_error** | Last error message (set when status is `error`, `connection_failed`, or `channel_errors`) |
| **{device_name}_last_read_at** | ISO 8601 UTC timestamp of the last successful poll cycle |

### Per-Channel Measurement Tags

| Tag | Description |
|-----|-------------|
| **{device_name}_{channel_name}** | The latest measurement value for the channel (e.g. `station_1_temperature` = `22.5`) |

For example, with a device named `station_1` and channels `temperature`, `humidity`, and `pressure`, the following tags would be created:

| Tag | Example Value |
|-----|---------------|
| `station_1_status` | `"polling"` |
| `station_1_last_read_at` | `"2026-02-06T12:00:00+00:00"` |
| `station_1_temperature` | `22.5` |
| `station_1_humidity` | `65.3` |
| `station_1_pressure` | `1013.25` |

<br/>

## How It Works

1. **Setup** - On startup, the app reads the configuration and creates a UMB driver instance and state machine for each configured device. Each device starts in the `disconnected` state.
2. **Connect** - During the main loop, disconnected devices attempt to open their configured serial port. On success, the device transitions to the `polling` state.
3. **Poll** - For each device in the `polling` state, the app sends UMB online data queries (command 0x23) for every configured channel. Each query builds a binary frame with CRC-16, sends it over serial, reads the response, verifies the CRC, and parses the typed measurement value.
4. **Publish tags** - Successful readings are published as doover tags using the naming pattern `{device_name}_{channel_name}`. Status and timestamp tags are also updated.
5. **Optional channel publish** - If enabled, consolidated readings are also published to a doover data channel as a JSON payload containing the device name, timestamp, and all readings.
6. **Error recovery** - Communication errors (timeouts, CRC failures) trigger a transition to the `error` state. After a 30-second retry delay, the device automatically transitions back to `disconnected` and attempts to reconnect.

<br/>

## Integrations

This device app works with:

- **Lufft UMB weather stations** - Any Lufft weather station supporting the UMB binary protocol over RS485 serial (e.g. WS series, WSx00 compact stations)
- **Doover tag system** - Publishes measurement data as doover tags, making them available to dashboards, processors, and other apps on the platform
- **Doover data channels** - Optionally streams consolidated readings to a data channel for time-series logging and downstream processing

<br/>

## Need Help?

- Email: support@doover.com
- [Doover Documentation](https://docs.doover.com)
- [App Developer Documentation](https://github.com/getdoover/luft-weather-station/blob/main/DEVELOPMENT.md)

<br/>

## Version History

### v0.1.0 (Current)
- Initial release
- Multi-device UMB polling over RS485 serial
- Per-device state machine with automatic reconnection
- Configurable measurement channels with tag publishing
- Optional data channel streaming
- Built-in dummy driver for testing

<br/>

## License

This app is licensed under the [Apache License 2.0](https://github.com/getdoover/luft-weather-station/blob/main/LICENSE).
