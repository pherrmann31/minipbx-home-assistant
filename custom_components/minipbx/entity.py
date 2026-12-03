"""Shared entity behavior for MiniPBX."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MiniPbxConfigEntry, MiniPbxCoordinator


class MiniPbxEntity(CoordinatorEntity[MiniPbxCoordinator]):
    """Associate an entity with a stable installation and its coordinator."""

    _attr_has_entity_name = True

    def __init__(self, entry: MiniPbxConfigEntry, key: str) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._attr_translation_key = key
