"""Connect a Systemair SAVE Internet Access Module via its local HTTP interface."""

from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .coordinator import IAMConfigEntry, IAMCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: IAMConfigEntry) -> bool:
    """Verify connectivity before exposing entities."""
    coordinator = IAMCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IAMConfigEntry) -> bool:
    """Detach all platforms and stop polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
