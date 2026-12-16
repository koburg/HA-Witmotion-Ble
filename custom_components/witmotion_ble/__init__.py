"""WitMotion BLE integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .client import WitMotionClient

PLATFORMS = [Platform.SENSOR]
type WitMotionEntry = ConfigEntry[WitMotionClient]


async def async_setup_entry(hass: HomeAssistant, entry: WitMotionEntry) -> bool:
    """Set up a sensor."""
    client = WitMotionClient(hass, entry.data[CONF_ADDRESS], entry.title)
    entry.runtime_data = client
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    client.start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WitMotionEntry) -> bool:
    """Unload a sensor."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    return True
