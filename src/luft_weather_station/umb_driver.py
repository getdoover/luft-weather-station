"""
Lufft UMB (Universal Measurement Bus) protocol driver.

Implements the binary UMB protocol for communicating with Lufft weather stations
over RS485 serial connections. Handles frame assembly, CRC-16 calculation,
online data queries, and response parsing.

Reference: https://www.lufft.com/download/manual-lufft-umb-protocol-en/
"""

import struct
import logging
import time

import serial

log = logging.getLogger(__name__)

# UMB frame delimiters
SOH = 0x01
STX = 0x02
ETX = 0x03
EOT = 0x04

# UMB protocol version
PROTOCOL_VERSION = 0x10

# Device class bytes
TO_CLASS = 0x70  # Weather station class
FROM_CLASS = 0xF0  # PC / master class

# Default master address
DEFAULT_FROM_ADDR = 0x0001

# UMB commands
CMD_ONLINE_DATA = 0x23
CMD_VERSION = 0x10

# UMB data type codes
DATA_TYPES = {
    16: ("B", "uint8"),       # unsigned 8-bit
    17: ("b", "int8"),        # signed 8-bit
    18: ("<H", "uint16"),     # unsigned 16-bit LE
    19: ("<h", "int16"),      # signed 16-bit LE
    20: ("<I", "uint32"),     # unsigned 32-bit LE
    21: ("<i", "int32"),      # signed 32-bit LE
    22: ("<f", "float32"),    # IEEE 754 float LE
    23: ("<d", "float64"),    # IEEE 754 double LE
}

# UMB status codes
STATUS_OK = 0x00
STATUS_CODES = {
    0x00: "OK",
    0x10: "Unknown command",
    0x11: "Invalid parameter",
    0x12: "Invalid header version",
    0x13: "Invalid version",
    0x14: "Invalid password",
    0x15: "Access denied",
    0x16: "Busy",
    0x20: "Unknown channel",
    0x21: "Channel not available",
    0x22: "Channel overrange",
    0x23: "Channel underrange",
    0x24: "Channel not ready",
    0x25: "Channel error",
    0x30: "Hardware error",
    0x31: "Device not ready",
    0x32: "Calibration error",
    0x33: "Value too high",
    0x34: "Value too low",
    0x35: "Value error",
    0x36: "Measurement error",
}


def _crc16(data: bytes) -> int:
    """
    Calculate UMB CRC-16 checksum.

    Uses reflected CRC-16 with init=0xFFFF, polynomial=0x8408.
    The CRC is computed over the frame bytes between SOH and ETX (inclusive).
    """
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0x8408
            else:
                crc >>= 1
    return crc & 0xFFFF


class UMBError(Exception):
    """Base exception for UMB protocol errors."""
    pass


class UMBCRCError(UMBError):
    """CRC check failed on received frame."""
    pass


class UMBStatusError(UMBError):
    """Device returned a non-zero status code."""

    def __init__(self, status_code: int, message: str = ""):
        self.status_code = status_code
        self.status_text = STATUS_CODES.get(status_code, f"Unknown (0x{status_code:02X})")
        super().__init__(message or f"UMB status error: {self.status_text} (0x{status_code:02X})")


class UMBTimeoutError(UMBError):
    """No response received within the timeout period."""
    pass


class UMBDriver:
    """
    Driver for communicating with a single Lufft UMB weather station device
    over a serial/RS485 connection.
    """

    def __init__(
        self,
        port: str,
        baud_rate: int = 19200,
        device_id: int = 1,
        timeout: float = 2.0,
        retries: int = 2,
    ):
        self.port = port
        self.baud_rate = baud_rate
        self.device_id = device_id
        self.timeout = timeout
        self.retries = retries
        self._serial: serial.Serial | None = None

    @property
    def is_connected(self) -> bool:
        """Check if the serial port is open and connected."""
        return self._serial is not None and self._serial.is_open

    def connect(self) -> None:
        """Open the serial port connection."""
        if self.is_connected:
            return

        try:
            self._serial = serial.Serial(
                port=self.port,
                baudrate=self.baud_rate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self.timeout,
            )
            log.info(f"Connected to UMB device {self.device_id} on {self.port} at {self.baud_rate} baud")
        except serial.SerialException as e:
            self._serial = None
            raise UMBError(f"Failed to open serial port {self.port}: {e}") from e

    def disconnect(self) -> None:
        """Close the serial port connection."""
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception as e:
                log.warning(f"Error closing serial port: {e}")
            finally:
                self._serial = None
            log.info(f"Disconnected from UMB device {self.device_id} on {self.port}")

    def _build_frame(self, command: int, command_version: int, payload: bytes) -> bytes:
        """
        Build a complete UMB frame.

        Frame structure:
            SOH | VER | TO_ADDR(2) | TO_CLASS | FROM_ADDR(2) | FROM_CLASS | LEN(1) | STX |
            CMD | CMD_VER | PAYLOAD... | ETX | CRC(2) | EOT
        """
        to_addr = struct.pack("<H", self.device_id)
        from_addr = struct.pack("<H", DEFAULT_FROM_ADDR)

        # Payload length = CMD(1) + CMD_VER(1) + payload data
        payload_len = 2 + len(payload)

        # Build the portion from SOH to ETX (inclusive) for CRC calculation
        frame_body = bytes([
            SOH,
            PROTOCOL_VERSION,
            *to_addr,
            TO_CLASS,
            *from_addr,
            FROM_CLASS,
            payload_len,
            STX,
            command,
            command_version,
            *payload,
            ETX,
        ])

        # Calculate CRC over frame body (SOH through ETX)
        crc = _crc16(frame_body)
        crc_bytes = struct.pack("<H", crc)

        # Complete frame
        return frame_body + crc_bytes + bytes([EOT])

    def _parse_response(self, data: bytes) -> tuple[int, int, bytes]:
        """
        Parse a UMB response frame.

        Returns:
            Tuple of (command, status_code, response_payload)

        Raises:
            UMBCRCError: If CRC check fails
            UMBError: If frame structure is invalid
        """
        if len(data) < 15:  # Minimum frame size
            raise UMBError(f"Response too short: {len(data)} bytes")

        # Verify frame delimiters
        if data[0] != SOH:
            raise UMBError(f"Invalid SOH byte: 0x{data[0]:02X}")

        # Find ETX position
        etx_pos = None
        for i in range(len(data) - 3, 8, -1):  # Search backwards, skip CRC+EOT
            if data[i] == ETX:
                etx_pos = i
                break

        if etx_pos is None:
            raise UMBError("ETX delimiter not found in response")

        if data[-1] != EOT:
            raise UMBError(f"Invalid EOT byte: 0x{data[-1]:02X}")

        # Verify CRC (SOH through ETX)
        frame_body = data[:etx_pos + 1]
        received_crc = struct.unpack("<H", data[etx_pos + 1:etx_pos + 3])[0]
        calculated_crc = _crc16(frame_body)

        if received_crc != calculated_crc:
            raise UMBCRCError(
                f"CRC mismatch: received 0x{received_crc:04X}, "
                f"calculated 0x{calculated_crc:04X}"
            )

        # Extract payload length
        payload_len = data[9]

        # STX is at position 10
        if data[10] != STX:
            raise UMBError(f"Invalid STX byte: 0x{data[10]:02X}")

        # Command is at position 11, command version at 12
        command = data[11]
        cmd_version = data[12]

        # Payload starts at position 13, runs for (payload_len - 2) bytes
        response_payload = data[13:13 + payload_len - 2]

        # First byte of response payload is the status code
        if len(response_payload) < 1:
            raise UMBError("Response payload is empty")

        status_code = response_payload[0]
        value_payload = response_payload[1:] if len(response_payload) > 1 else b""

        return command, status_code, value_payload

    def _read_response(self) -> bytes:
        """
        Read a complete UMB response frame from the serial port.

        Reads until EOT byte is found or timeout occurs.
        """
        if not self.is_connected:
            raise UMBError("Not connected to serial port")

        data = bytearray()
        start_time = time.monotonic()

        while True:
            remaining = self.timeout - (time.monotonic() - start_time)
            if remaining <= 0:
                if len(data) == 0:
                    raise UMBTimeoutError("No response received within timeout")
                raise UMBTimeoutError(f"Incomplete response ({len(data)} bytes) within timeout")

            byte = self._serial.read(1)
            if not byte:
                if len(data) == 0:
                    raise UMBTimeoutError("No response received within timeout")
                continue

            data.extend(byte)

            # Check if we've received a complete frame (ends with EOT)
            if byte[0] == EOT and len(data) >= 15:
                return bytes(data)

    def _send_and_receive(self, command: int, command_version: int, payload: bytes) -> tuple[int, bytes]:
        """
        Send a command and receive the response.

        Returns:
            Tuple of (status_code, response_payload)
        """
        if not self.is_connected:
            raise UMBError("Not connected to serial port")

        frame = self._build_frame(command, command_version, payload)

        # Flush input buffer before sending
        self._serial.reset_input_buffer()

        # Send frame
        self._serial.write(frame)
        self._serial.flush()

        # Read response
        response = self._read_response()

        # Parse response
        resp_cmd, status_code, value_payload = self._parse_response(response)

        return status_code, value_payload

    def read_channel(self, channel_number: int) -> float | int | None:
        """
        Read a single measurement channel from the device.

        Sends an online data query (command 0x23) for the given channel number
        and returns the parsed measurement value.

        Args:
            channel_number: UMB channel number (e.g. 100 for temperature)

        Returns:
            The measurement value (float or int depending on data type),
            or None if the channel returned an error status.

        Raises:
            UMBError: On communication errors
            UMBCRCError: On CRC check failures
            UMBTimeoutError: On timeout
            UMBStatusError: On non-OK device status (if not handled)
        """
        # Payload is channel number as 2-byte little-endian
        payload = struct.pack("<H", channel_number)

        last_error = None
        for attempt in range(self.retries + 1):
            try:
                status_code, value_payload = self._send_and_receive(
                    CMD_ONLINE_DATA, CMD_VERSION, payload
                )

                if status_code != STATUS_OK:
                    raise UMBStatusError(status_code)

                # Parse the typed value from the response
                # Response format: channel_number(2) + data_type(1) + value(N)
                if len(value_payload) < 4:
                    raise UMBError(
                        f"Value payload too short for channel {channel_number}: "
                        f"{len(value_payload)} bytes"
                    )

                resp_channel = struct.unpack("<H", value_payload[0:2])[0]
                data_type_code = value_payload[2]
                raw_value = value_payload[3:]

                if resp_channel != channel_number:
                    raise UMBError(
                        f"Channel mismatch: requested {channel_number}, "
                        f"received {resp_channel}"
                    )

                # Decode the value based on data type code
                if data_type_code not in DATA_TYPES:
                    raise UMBError(
                        f"Unknown data type code {data_type_code} for channel {channel_number}"
                    )

                fmt, type_name = DATA_TYPES[data_type_code]
                expected_size = struct.calcsize(fmt)
                if len(raw_value) < expected_size:
                    raise UMBError(
                        f"Insufficient data for type {type_name}: "
                        f"expected {expected_size} bytes, got {len(raw_value)}"
                    )

                value = struct.unpack(fmt, raw_value[:expected_size])[0]
                return value

            except UMBTimeoutError as e:
                last_error = e
                if attempt < self.retries:
                    log.warning(
                        f"Timeout reading channel {channel_number} from device "
                        f"{self.device_id} (attempt {attempt + 1}/{self.retries + 1}), retrying..."
                    )
                    time.sleep(0.1)
                    continue
                raise

            except UMBCRCError as e:
                last_error = e
                if attempt < self.retries:
                    log.warning(
                        f"CRC error reading channel {channel_number} from device "
                        f"{self.device_id} (attempt {attempt + 1}/{self.retries + 1}), retrying..."
                    )
                    time.sleep(0.1)
                    continue
                raise

        # Should not reach here, but just in case
        raise last_error or UMBError("Unknown error during read_channel")


class UMBDummyDriver:
    """
    Dummy UMB driver for testing and simulation.

    Returns simulated measurement values without requiring real hardware.
    """

    # Simulated value ranges per channel range
    CHANNEL_RANGES = {
        (100, 199): (15.0, 35.0, "temperature"),     # Temperature in C
        (200, 299): (30.0, 90.0, "humidity"),         # Humidity in %RH
        (300, 399): (990.0, 1030.0, "pressure"),      # Pressure in hPa
        (400, 499): (0.0, 25.0, "wind_speed"),        # Wind speed in m/s
        (500, 599): (0.0, 360.0, "wind_direction"),   # Wind direction in degrees
        (600, 699): (0.0, 10.0, "precipitation"),     # Precipitation in mm
    }

    def __init__(self, port: str = "", baud_rate: int = 19200, device_id: int = 1, **kwargs):
        self.port = port
        self.baud_rate = baud_rate
        self.device_id = device_id
        self._connected = False
        self._read_count = 0

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self) -> None:
        self._connected = True
        log.info(f"Dummy UMB driver connected (device_id={self.device_id})")

    def disconnect(self) -> None:
        self._connected = False
        log.info(f"Dummy UMB driver disconnected (device_id={self.device_id})")

    def read_channel(self, channel_number: int) -> float:
        """Return a simulated value based on the channel number range."""
        import random

        self._read_count += 1

        for (low, high), (min_val, max_val, name) in self.CHANNEL_RANGES.items():
            if low <= channel_number <= high:
                # Generate a value that varies slightly each time
                base = (min_val + max_val) / 2
                variation = (max_val - min_val) * 0.3
                value = base + random.uniform(-variation, variation)
                return round(value, 2)

        # Unknown channel range, return a generic value
        return round(random.uniform(0, 100), 2)
