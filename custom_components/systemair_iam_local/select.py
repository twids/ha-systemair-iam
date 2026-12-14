"""Manual fan speed selector."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import LEVELS
from .const import DOMAIN
from .coordinator import IAMConfigEntry
from .entity import IAMEntity

PARALLEL_UPDATES = 0
LEVEL_NAMES = {level: name for name, level in LEVELS.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IAMConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Expose the three supported manual speeds."""
    async_add_entities([ManualLevel(entry.runtime_data, "manual_level")])


class ManualLevel(IAMEntity, SelectEntity):
    """Offer only valid manual speeds when manual control is already active."""

    _attr_options = list(LEVELS)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.can_set_level

    @property
    def current_option(self) -> str | None:
        return LEVEL_NAMES.get(self.coordinator.data.level)

    async def async_select_option(self, option: str) -> None:
        """Check the live state before changing speed."""
        if option not in LEVELS:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="locked"
            )
        await self.coordinator.async_command(option)
