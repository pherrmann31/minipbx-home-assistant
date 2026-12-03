"""Availability indicator for a MiniPBX."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MiniPbxConfigEntry
from .entity import MiniPbxEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MiniPbxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the installation's connectivity indicator."""
    async_add_entities([MiniPbxAvailability(entry, "online")])


class MiniPbxAvailability(MiniPbxEntity, BinarySensorEntity):
    """Show off on both API failure and online=false."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_available = True

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.data.online
