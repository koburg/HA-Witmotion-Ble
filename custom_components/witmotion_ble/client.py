"""Maintain a connection using Home Assistant's Bluetooth devices."""

import asyncio
import logging
import time
from collections.abc import Callable
from contextlib import suppress

from bleak import BleakClient, BleakError
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback

from .const import NOTIFY_UUID, WRITE_UUID
from .protocol import StreamDecoder

_LOGGER = logging.getLogger(__name__)
RETRY_SECONDS = 15
DATA_TIMEOUT = 30
UPDATE_INTERVAL = 1


class UnsupportedOutputMode(Exception):
    """The sensor is not configured to send the expected measurements."""


class WitMotionClient:
    """Keep receiving and publish the latest measurements."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        self.hass = hass
        self.address = address
        self.name = name
        self.values: dict[str, float] = {}
        self.available = False
        self._listeners: list[Callable[[], None]] = []
        self._task: asyncio.Task | None = None
        self._data_event = asyncio.Event()
        self._mode_event = asyncio.Event()
        self._decoder = StreamDecoder()
        self._last_update = 0.0

    @callback
    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Subscribe to data and availability changes."""
        self._listeners.append(listener)

        @callback
        def unsubscribe() -> None:
            self._listeners.remove(listener)

        return unsubscribe

    @callback
    def _notify_listeners(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    @callback
    def _on_data(
        self, characteristic: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        frames = self._decoder.feed(data)
        if self._decoder.output_mode is not None:
            self._mode_event.set()
        if not frames or self._decoder.output_mode != 0:
            return
        self.values = frames[-1]
        self._data_event.set()
        now = time.monotonic()
        if not self.available or now - self._last_update >= UPDATE_INTERVAL:
            self.available = True
            self._last_update = now
            self._notify_listeners()

    @callback
    def start(self) -> None:
        """Start the background connection loop."""
        self._task = self.hass.async_create_background_task(
            self._run(), f"{self.name} Bluetooth"
        )

    async def stop(self) -> None:
        """Stop the background connection and wait for cleanup."""
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _run(self) -> None:
        while True:
            device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if device is None:
                _LOGGER.debug("No connectable Bluetooth path to %s", self.name)
                await asyncio.sleep(RETRY_SECONDS)
                continue
            client = None
            disconnected = asyncio.Event()
            self._decoder = StreamDecoder()
            self._data_event.clear()
            self._mode_event.clear()

            @callback
            def on_disconnect(_: BleakClient) -> None:
                disconnected.set()
                self._data_event.set()
                self._mode_event.set()

            try:
                client = await establish_connection(
                    BleakClient,
                    device,
                    self.name,
                    disconnected_callback=on_disconnect,
                    max_attempts=2,
                    timeout=20,
                )
                await client.start_notify(NOTIFY_UUID, self._on_data)
                await client.write_gatt_char(
                    WRITE_UUID, b"\xff\xaa\x27\x96\x00", response=False
                )
                await asyncio.wait_for(self._mode_event.wait(), 10)
                if disconnected.is_set():
                    raise BleakError("Disconnected while reading output mode")
                if self._decoder.output_mode != 0:
                    raise UnsupportedOutputMode(
                        f"Unsupported output mode {self._decoder.output_mode}; select "
                        "acceleration, angular velocity and angles in the WitMotion application"
                    )
                while client.is_connected and not disconnected.is_set():
                    await asyncio.wait_for(self._data_event.wait(), DATA_TIMEOUT)
                    self._data_event.clear()
            except (BleakError, OSError, TimeoutError, UnsupportedOutputMode) as err:
                _LOGGER.warning("Bluetooth connection to %s failed: %s", self.name, err)
            finally:
                if self.available:
                    self.available = False
                    self._notify_listeners()
                if client is not None and client.is_connected:
                    try:
                        await client.disconnect()
                    except (BleakError, OSError, TimeoutError) as err:
                        _LOGGER.debug("Disconnecting %s failed: %s", self.name, err)
            await asyncio.sleep(RETRY_SECONDS)
