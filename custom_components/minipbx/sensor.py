"""Count and extension status sensors for MiniPBX."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import COUNT_FIELDS, DETAIL_COUNT_FIELDS, EXTENSION_STATES
from .coordinator import MiniPbxConfigEntry
from .entity import MiniPbxEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MiniPbxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add counters and discover newly reported extensions and queues."""
    coordinator = entry.runtime_data
    known_extensions: set[str] = set()
    known_queues: set[str] = set()

    @callback
    def discover_entities() -> None:
        if not coordinator.last_update_success or not coordinator.data.online:
            return
        new_extensions = coordinator.data.extensions.keys() - known_extensions
        new_queues = coordinator.data.queues.keys() - known_queues
        known_extensions.update(new_extensions)
        known_queues.update(new_queues)
        if new_extensions or new_queues:
            async_add_entities(
                [
                    *(
                        MiniPbxExtension(entry, number)
                        for number in sorted(new_extensions)
                    ),
                    *(
                        MiniPbxQueue(entry, identifier)
                        for identifier in sorted(new_queues)
                    ),
                ]
            )

    async_add_entities(
        [MiniPbxCount(entry, field) for field in (*COUNT_FIELDS, *DETAIL_COUNT_FIELDS)]
    )
    entry.async_on_unload(coordinator.async_add_listener(discover_entities))
    discover_entities()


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
        if field == "calls_processed_since_start":
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.data.counts.get(self._field) is not None
        )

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

    @property
    def extra_state_attributes(self) -> dict[str, str | int | None] | None:
        if self.available and (
            details := self.coordinator.data.extension_details.get(self._number)
        ):
            return {
                "extension_name": details.name,
                "active_channels": details.active_channels,
            }
        return None


class MiniPbxQueue(MiniPbxReading, SensorEntity):
    """Show the current waiting count for one stable queue ID."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: MiniPbxConfigEntry, identifier: str) -> None:
        super().__init__(entry, f"queue_{identifier}_waiting_calls")
        self._identifier = identifier
        self._attr_translation_key = "queue_waiting_calls"
        self._attr_translation_placeholders = {"queue_id": identifier}

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        queue = self.coordinator.data.queues.get(self._identifier)
        return queue is not None and queue.waiting_calls is not None

    @property
    def native_value(self) -> int | None:
        if self.available:
            return self.coordinator.data.queues[self._identifier].waiting_calls
        return None

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        if super().available and (
            queue := self.coordinator.data.queues.get(self._identifier)
        ):
            return {"queue_name": queue.name}
        return None
