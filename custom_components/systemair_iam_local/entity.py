"""Common metadata for a single configured ventilation unit."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import IAMCoordinator


class IAMEntity(CoordinatorEntity[IAMCoordinator]):
    """Associate all platforms with the same device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: IAMCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="Systemair",
            model="SAVE IAM",
            name="Systemair SAVE",
        )
