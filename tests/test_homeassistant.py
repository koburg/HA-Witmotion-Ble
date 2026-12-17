"""Integration tests against Home Assistant."""

from types import SimpleNamespace
from struct import pack
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry, MockModule, mock_integration

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.witmotion_ble.const import DOMAIN

ADDRESS = "AA:BB:CC:DD:EE:FF"
DEVICE = SimpleNamespace(name="WT901BLE67", address=ADDRESS, connectable=True)


@pytest.fixture(autouse=True)
def mock_bluetooth_adapters(verify_cleanup, hass):
    mock_integration(hass, MockModule("bluetooth_adapters"))


@pytest.mark.asyncio
async def test_bluetooth_discovery_and_duplicate(hass):
    with (
        patch("custom_components.witmotion_ble.async_setup_entry", return_value=True),
        patch("custom_components.witmotion_ble.async_unload_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=DEVICE
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "bluetooth_confirm"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_ADDRESS] == ADDRESS
        await hass.async_block_till_done()

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=DEVICE
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "already_configured"
        assert await hass.config_entries.async_unload(
            hass.config_entries.async_entries(DOMAIN)[0].entry_id
        )


@pytest.mark.asyncio
async def test_user_selects_discovered_sensor(hass):
    with (
        patch(
            "custom_components.witmotion_ble.config_flow.bluetooth.async_discovered_service_info",
            return_value=[DEVICE],
        ),
        patch("custom_components.witmotion_ble.async_setup_entry", return_value=True),
        patch("custom_components.witmotion_ble.async_unload_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADDRESS: ADDRESS}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_ADDRESS] == ADDRESS
        await hass.async_block_till_done()
        assert await hass.config_entries.async_unload(result["result"].entry_id)


@pytest.mark.asyncio
async def test_entry_creates_entities_and_unloads(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=DEVICE.name,
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS},
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.witmotion_ble.client.bluetooth.async_ble_device_from_address",
        return_value=None,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert len(hass.states.async_entity_ids("sensor")) == 10
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{ADDRESS}_acceleration_x"
        )
        assert entity_id is not None
        assert hass.states.get(entity_id).state == "unavailable"
        client = entry.runtime_data
        client._on_data(None, bytearray(b"\x55\x71\x96\x00\x00\x00" + bytes(14)))
        client._on_data(
            None,
            bytearray(b"\x55\x61" + pack("<9h", 2048, *([0] * 8))),
        )
        assert float(hass.states.get(entity_id).state) == pytest.approx(9.80665, rel=0.001)
        battery_id = registry.async_get_entity_id("sensor", DOMAIN, f"{ADDRESS}_battery")
        assert battery_id is not None
        assert hass.states.get(battery_id).state == "unavailable"
        client._on_data(None, bytearray(b"\x55\x71\x64\x00" + pack("<H", 387) + bytes(14)))
        assert hass.states.get(battery_id).state == "75"
        assert hass.states.get(battery_id).attributes["device_class"] == "battery"
        assert hass.states.get(battery_id).attributes["unit_of_measurement"] == "%"
        assert float(hass.states.get(entity_id).state) == pytest.approx(9.80665, rel=0.001)
        assert await hass.config_entries.async_unload(entry.entry_id)
