"""Home Assistant integration for the local MiniPBX status API."""

from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import MiniPbxConfigEntry, MiniPbxCoordinator
from .services import async_register_actions

PLATFORMS = (Platform.BINARY_SENSOR, Platform.SENSOR)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register actions once, independently of config entry load state."""
    async_register_actions(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MiniPbxConfigEntry) -> bool:
    """Validate first and then set up all platforms."""
    coordinator = await MiniPbxCoordinator.async_create(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer="MiniPBX",
        name=entry.title,
        configuration_url=entry.data[CONF_URL],
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MiniPbxConfigEntry) -> bool:
    """Unload both platforms."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
