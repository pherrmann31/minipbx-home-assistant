"""Export only explicitly permitted MiniPBX diagnostic fields."""

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .const import CONF_CA, UPDATE_INTERVAL
from .coordinator import MiniPbxConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MiniPbxConfigEntry
) -> dict[str, Any]:
    """Omit connection settings, raw status and identifying information."""
    update_success = None
    if entry.state is ConfigEntryState.LOADED:
        update_success = entry.runtime_data.last_update_success
    return {
        "uses_custom_ca": bool(entry.data.get(CONF_CA)),
        "update_interval_seconds": int(UPDATE_INTERVAL.total_seconds()),
        "last_update_success": update_success,
    }
