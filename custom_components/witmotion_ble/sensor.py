"""Sensors for WitMotion BLE."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import DEGREE, PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WitMotionEntry
from .client import WitMotionClient
from .const import DOMAIN
from .protocol import KEYS


def _description(key: str) -> SensorEntityDescription:
    if key.startswith("acceleration"):
        unit = "m/s²"
    elif key.startswith("angular_velocity"):
        unit = "°/s"
    else:
        unit = DEGREE
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=unit,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
    )


DESCRIPTIONS = tuple(_description(key) for key in KEYS) + (
    SensorEntityDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WitMotionEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        WitMotionSensor(entry.runtime_data, description) for description in DESCRIPTIONS
    )


class WitMotionSensor(SensorEntity):
    """One measurement from a WitMotion device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, client: WitMotionClient, description: SensorEntityDescription
    ) -> None:
        self.client = client
        self.entity_description = description
        self._attr_unique_id = f"{client.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, client.address)},
            connections={(CONNECTION_BLUETOOTH, client.address)},
            manufacturer="WitMotion",
            name=client.name,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.client.subscribe(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return self.client.available and (
            self.entity_description.key != "battery" or "battery" in self.client.values
        )

    @property
    def native_value(self) -> float | None:
        return self.client.values.get(self.entity_description.key)
