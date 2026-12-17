"""Exercise the streaming client with a fake Bluetooth connection."""

import asyncio
import importlib.util
from pathlib import Path
from struct import pack
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parents[1] / "custom_components" / "witmotion_ble"
PACKAGE = "test_witmotion_ble"


def load_client():
    package = types.ModuleType(PACKAGE)
    package.__path__ = [str(ROOT)]
    bleak = types.ModuleType("bleak")
    bleak.BleakClient = type("BleakClient", (), {})
    bleak.BleakError = type("BleakError", (Exception,), {})
    characteristic = types.ModuleType("bleak.backends.characteristic")
    characteristic.BleakGATTCharacteristic = object
    retry = types.ModuleType("bleak_retry_connector")
    retry.establish_connection = None
    homeassistant = types.ModuleType("homeassistant")
    components = types.ModuleType("homeassistant.components")
    components.bluetooth = types.SimpleNamespace(async_ble_device_from_address=None)
    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = object
    core.callback = lambda func: func
    modules = {
        PACKAGE: package,
        "bleak": bleak,
        "bleak.backends": types.ModuleType("bleak.backends"),
        "bleak.backends.characteristic": characteristic,
        "bleak_retry_connector": retry,
        "homeassistant": homeassistant,
        "homeassistant.components": components,
        "homeassistant.core": core,
    }
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.client", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


client_module = load_client()
FRAME = b"\x55\x61" + pack("<9h", *([100] * 9))
MODE_ZERO = b"\x55\x71\x96\x00\x00\x00" + bytes(14)


class TestClient(unittest.IsolatedAsyncioTestCase):
    async def test_disconnect_marks_unavailable_and_retries(self):
        updates = []
        disconnected = asyncio.Event()

        class FakeBleakClient:
            is_connected = True

            async def start_notify(self, uuid, callback):
                self.callback = callback

            async def write_gatt_char(self, uuid, data, response):
                self.callback(None, bytearray(MODE_ZERO + FRAME))
                self.is_connected = False
                self.on_disconnect(self)
                disconnected.set()

            async def disconnect(self):
                self.is_connected = False

        fake = FakeBleakClient()

        async def connect(*args, disconnected_callback, **kwargs):
            fake.on_disconnect = disconnected_callback
            return fake

        class Hass:
            def async_create_background_task(self, coro, name):
                return asyncio.create_task(coro, name=name)

        client = client_module.WitMotionClient(Hass(), "address", "sensor")
        client.subscribe(lambda: updates.append(client.available))
        with (
            patch.object(client_module.bluetooth, "async_ble_device_from_address", return_value=object()),
            patch.object(client_module, "establish_connection", connect),
            patch.object(client_module, "RETRY_SECONDS", 60),
        ):
            client.start()
            await asyncio.wait_for(disconnected.wait(), 1)
            await asyncio.sleep(0)
            self.assertEqual(updates, [True, False])
            self.assertFalse(client.available)
            await client.stop()
            self.assertIsNone(client._task)

    async def test_data_updates_latest_values_and_throttles_writes(self):
        client = client_module.WitMotionClient(object(), "address", "sensor")
        updates = []
        unsubscribe = client.subscribe(lambda: updates.append(client.values))
        client._on_data(None, bytearray(MODE_ZERO))
        with patch.object(client_module.time, "monotonic", side_effect=[10, 10.1, 11.1]):
            client._on_data(None, bytearray(FRAME))
            client._on_data(None, bytearray(FRAME))
            client._on_data(None, bytearray(FRAME))
        self.assertEqual(len(updates), 2)
        self.assertEqual(len(client.values), 9)
        unsubscribe()

    async def test_unverified_or_unsupported_mode_never_publishes_values(self):
        client = client_module.WitMotionClient(object(), "address", "sensor")
        client._on_data(None, bytearray(FRAME))
        self.assertFalse(client.available)
        client._on_data(None, bytearray(b"\x55\x71\x96\x00\x01\x00" + bytes(14)))
        client._on_data(None, bytearray(FRAME))
        self.assertFalse(client.available)
        self.assertEqual(client.values, {})

    async def test_battery_is_merged_with_motion_and_notifies_listeners(self):
        client = client_module.WitMotionClient(object(), "address", "sensor")
        updates = []
        client.subscribe(lambda: updates.append(client.values.copy()))
        client._on_data(None, bytearray(MODE_ZERO + FRAME))
        client._on_data(None, bytearray(b"\x55\x71\x64\x00" + pack("<H", 393) + bytes(14)))
        self.assertEqual(updates[-1]["battery"], 90)
        self.assertIn("acceleration_x", updates[-1])
        client._on_data(None, bytearray(FRAME))
        self.assertEqual(client.values["battery"], 90)

    async def test_battery_polling_and_missing_response_do_not_interrupt_motion(self):
        battery_requested = asyncio.Event()
        commands = []

        class FakeBleakClient:
            is_connected = True

            async def start_notify(self, uuid, callback):
                self.callback = callback

            async def write_gatt_char(self, uuid, data, response):
                commands.append(data)
                if data[3] == 0x96:
                    self.callback(None, bytearray(MODE_ZERO + FRAME))
                elif data[3] == 0x64:
                    battery_requested.set()
                    self.callback(None, bytearray(FRAME))

            async def disconnect(self):
                self.is_connected = False

        async def connect(*args, **kwargs):
            return FakeBleakClient()

        class Hass:
            def async_create_background_task(self, coro, name):
                return asyncio.create_task(coro, name=name)

        client = client_module.WitMotionClient(Hass(), "address", "sensor")
        with (
            patch.object(client_module.bluetooth, "async_ble_device_from_address", return_value=object()),
            patch.object(client_module, "establish_connection", connect),
        ):
            client.start()
            await asyncio.wait_for(battery_requested.wait(), 1)
            self.assertEqual(commands, [b"\xff\xaa\x27\x96\x00", b"\xff\xaa\x27\x64\x00"])
            self.assertTrue(client.available)
            self.assertNotIn("battery", client.values)
            await client.stop()

    async def test_stale_battery_is_removed_without_stopping_motion(self):
        requested = asyncio.Event()

        class FakeBleakClient:
            is_connected = True

            async def start_notify(self, uuid, callback):
                self.callback = callback

            async def write_gatt_char(self, uuid, data, response):
                if data[3] == 0x96:
                    self.callback(None, bytearray(MODE_ZERO + FRAME))
                else:
                    requested.set()

            async def disconnect(self):
                self.is_connected = False

        fake = FakeBleakClient()

        async def connect(*args, **kwargs):
            return fake

        class Hass:
            def async_create_background_task(self, coro, name):
                return asyncio.create_task(coro, name=name)

        client = client_module.WitMotionClient(Hass(), "address", "sensor")
        with (
            patch.object(client_module.bluetooth, "async_ble_device_from_address", return_value=object()),
            patch.object(client_module, "establish_connection", connect),
            patch.object(client_module, "BATTERY_STALE_AFTER", 0.01),n        ):
            client.start()
            await asyncio.wait_for(requested.wait(), 1)
            fake.callback(None, bytearray(b"\x55\x71\x64\x00" + pack("<H", 393) + bytes(14)))
            self.assertEqual(client.values["battery"], 90)
            await asyncio.sleep(0.02)
            with self.assertLogs(client_module.__name__, level="WARNING"):
                fake.callback(None, bytearray(FRAME))
                await asyncio.sleep(0.01)
            self.assertNotIn("battery", client.values)
            self.assertTrue(client.available)
            await client.stop()

    async def test_retries_after_connect_failure_and_cleans_up(self):
        connected = asyncio.Event()
        disconnected = asyncio.Event()
        attempts = 0

        class FakeBleakClient:
            is_connected = True

            async def start_notify(self, uuid, callback):
                self.callback = callback

            async def write_gatt_char(self, uuid, data, response):
                self.callback(None, bytearray(MODE_ZERO + FRAME))
                connected.set()

            async def disconnect(self):
                self.is_connected = False
                disconnected.set()

        fake = FakeBleakClient()

        async def connect(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise client_module.BleakError("connection failed")
            return fake

        class Hass:
            def async_create_background_task(self, coro, name):
                return asyncio.create_task(coro, name=name)

        client = client_module.WitMotionClient(Hass(), "address", "sensor")
        with (
            patch.object(client_module.bluetooth, "async_ble_device_from_address", return_value=object()),
            patch.object(client_module, "establish_connection", connect),
            patch.object(client_module, "RETRY_SECONDS", 0.01),
        ):
            client.start()
            await asyncio.wait_for(connected.wait(), 1)
            self.assertEqual(attempts, 2)
            self.assertTrue(client.available)
            await asyncio.wait_for(client.stop(), 1)
            self.assertTrue(disconnected.is_set())
            self.assertFalse(client.available)
