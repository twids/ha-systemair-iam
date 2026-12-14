"""Start or end a timed Refresh cycle."""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import IAMConfigEntry
from .entity import IAMEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IAMConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create both actions on the same device."""
    async_add_entities(
        [
            RefreshButton(entry.runtime_data, "refresh"),
            ResumeButton(entry.runtime_data, "resume"),
        ]
    )


class RefreshButton(IAMEntity, ButtonEntity):
    """Use the duration already configured on the unit."""

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.can_refresh

    async def async_press(self) -> None:
        await self.coordinator.async_command("refresh")


class ResumeButton(IAMEntity, ButtonEntity):
    """End Refresh early and return to manual operation."""

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.can_resume

    async def async_press(self) -> None:
        await self.coordinator.async_command("resume")
