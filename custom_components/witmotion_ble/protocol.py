"""Decode the WitMotion BLE 5.0 streaming measurements."""

from struct import unpack

STANDARD_GRAVITY = 9.80665
FRAME_SIZE = 20
KEYS = (
    "acceleration_x",
    "acceleration_y",
    "acceleration_z",
    "angular_velocity_x",
    "angular_velocity_y",
    "angular_velocity_z",
    "angle_x",
    "angle_y",
    "angle_z",
)


class StreamDecoder:
    """Reassemble notifications into fixed-length WitMotion frames."""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self.output_mode: int | None = None

    def feed(self, data: bytes | bytearray) -> list[dict[str, float]]:
        """Return measurements from all complete streaming frames."""
        self._buffer.extend(data)
        measurements = []
        while len(self._buffer) >= 2:
            if self._buffer[0] != 0x55 or self._buffer[1] not in (0x61, 0x71):
                del self._buffer[0]
                continue
            if len(self._buffer) < FRAME_SIZE:
                break
            frame = self._buffer[:FRAME_SIZE]
            del self._buffer[:FRAME_SIZE]
            if frame[1] == 0x71:
                if frame[2] == 0x96 and frame[3] == 0:
                    self.output_mode = int.from_bytes(frame[4:6], "little")
                continue
            values = unpack("<9h", frame[2:])
            scales = (16 * STANDARD_GRAVITY / 32768,) * 3 + (
                2000 / 32768,
            ) * 3 + (180 / 32768,) * 3
            measurements.append(
                {key: value * scale for key, value, scale in zip(KEYS, values, scales, strict=True)}
            )
        return measurements
