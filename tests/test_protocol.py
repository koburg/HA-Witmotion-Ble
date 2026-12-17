"""Tests for the BLE stream decoder, without a Home Assistant dependency."""

import importlib.util
from pathlib import Path
from struct import pack
import unittest

path = Path(__file__).parents[1] / "custom_components" / "witmotion_ble" / "protocol.py"
spec = importlib.util.spec_from_file_location("witmotion_protocol", path)
assert spec and spec.loader
protocol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protocol)


def frame(*values: int) -> bytes:
    return b"\x55\x61" + pack("<9h", *values)


class TestStreamDecoder(unittest.TestCase):
    def test_signed_values_and_units(self) -> None:
        data = frame(2048, -2048, 0, 16384, -16384, 0, 16384, -16384, -32768)
        result = protocol.StreamDecoder().feed(data)[0]
        self.assertAlmostEqual(result["acceleration_x"], 9.80665)
        self.assertAlmostEqual(result["acceleration_y"], -9.80665)
        self.assertEqual(result["angular_velocity_x"], 1000)
        self.assertEqual(result["angular_velocity_y"], -1000)
        self.assertEqual(result["angle_x"], 90)
        self.assertEqual(result["angle_y"], -90)
        self.assertEqual(result["angle_z"], -180)

    def test_fragmentation_noise_and_multiple_packets(self) -> None:
        decoder = protocol.StreamDecoder()
        data = frame(*([100] * 9))
        self.assertEqual(decoder.feed(b"\x00\x55\x55" + data[1:9]), [])
        results = decoder.feed(data[9:] + b"\x55\x71" + bytes(18) + data)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0], results[1])

    def test_empty_and_incomplete_packets(self) -> None:
        decoder = protocol.StreamDecoder()
        self.assertEqual(decoder.feed(b""), [])
        self.assertEqual(decoder.feed(b"\x55"), [])
        self.assertEqual(decoder.feed(b"\x61" + bytes(17)), [])
        self.assertEqual(len(decoder.feed(b"\x00")), 1)

    def test_reads_output_mode_without_treating_it_as_measurements(self) -> None:
        decoder = protocol.StreamDecoder()
        self.assertEqual(decoder.feed(b"\x55\x71\x96\x00\x02\x00" + bytes(14)), [])
        self.assertEqual(decoder.output_mode, 2)

    def test_battery_voltage_thresholds_and_invalid_readings(self) -> None:
        decoder = protocol.StreamDecoder()

        def battery(voltage: int) -> bytes:
            return b"\x55\x71\x64\x00" + pack("<H", voltage) + bytes(14)

        for voltage, expected in (
            (339, 0), (340, 5), (368, 15), (387, 75),
            (396, 90), (397, 100), (420, 100),
        ):
            self.assertEqual(decoder.feed(battery(voltage)), [{"battery": expected}])
        with self.assertLogs("witmotion_protocol", level="WARNING"):
            self.assertEqual(decoder.feed(battery(0)), [])
        self.assertEqual(decoder.feed(b"\x55\x71\x64\x01" + bytes(16)), [])


if __name__ == "__main__":
    unittest.main()
