"""Count and extension status sensors for MiniPBX."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import COUNT_FIELDS, EXTENSION_STATES
from .coordinator import MiniPbxConfigEntry
from .entity import MiniPbxEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MiniPbxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add counters and discover newly reported extensions over time."""
    coordinator = entry.runtime_data
    known_extensions: set[str] = set()

    @callback
    def add_extensions() -> None:
        if not coordinator.last_update_success or not coordinator.data.online:
            return
        new_extensions = coordinator.data.extensions.keys() - known_extensions
        if new_extensions:
            known_extensions.update(new_extensions)
            async_add_entities(
                [MiniPbxExtension(entry, number) for number in sorted(new_extensions)]
            )

    async_add_entities([MiniPbxCount(entry, field) for field in COUNT_FIELDS])
    entry.async_on_unload(coordinator.async_add_listener(add_extensions))
    add_extensions()


class MiniPbxReading(MiniPbxEntity):
    """Expose readings only when the latest snapshot is online."""

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.online


class MiniPbxCount(MiniPbxReading, SensorEntity):
    """Expose a counter from the shared snapshot."""

    def __init__(self, entry: MiniPbxConfigEntry, field: str) -> None:
        super().__init__(entry, field)
        self._field = field

    @property
    def native_value(self) -> int | None:
        if self.available:
            return self.coordinator.data.counts[self._field]
        return None


class MiniPbxExtension(MiniPbxReading, SensorEntity):
    """Expose the three SIP states of a single configured extension."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, entry: MiniPbxConfigEntry, number: str) -> None:
        super().__init__(entry, f"extension_{number}")
        self._number = number
        self._attr_options = list(EXTENSION_STATES)
        self._attr_translation_key = "extension"
        self._attr_translation_placeholders = {"number": number}

    @property
    def available(self) -> bool:
        return super().available and self._number in self.coordinator.data.extensions

    @property
    def native_value(self) -> str | None:
        if self.available:
            return self.coordinator.data.extensions[self._number]
        return None
