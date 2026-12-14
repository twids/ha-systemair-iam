"""Report whether temporary modes return to manual operation."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import MANUAL
from .coordinator import IAMConfigEntry
from .entity import IAMEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IAMConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Expose the unit's fallback setting as a read-only entity."""
    async_add_entities([ManualFallback(entry.runtime_data, "manual_fallback")])


class ManualFallback(IAMEntity, BinarySensorEntity):
    """Show whether the unit returns to manual mode."""

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.fallback == MANUAL
