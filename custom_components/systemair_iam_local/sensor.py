"""Read-only ventilation mode and Refresh timers."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import REFRESH
from .coordinator import IAMConfigEntry
from .entity import IAMEntity

PARALLEL_UPDATES = 0
MODES = [
    "auto",
    "manual",
    "crowded",
    "refresh",
    "fireplace",
    "away",
    "holiday",
    "cooker_hood",
    "vacuum_cleaner",
    "input_1",
    "input_2",
    "input_3",
    "pressure_guard",
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IAMConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Register sensors sharing a single coordinator."""
    async_add_entities(
        [
            Mode(entry.runtime_data, "mode"),
            RefreshDuration(entry.runtime_data, "refresh_duration"),
            RefreshRemaining(entry.runtime_data, "refresh_remaining"),
        ]
    )


class Mode(IAMEntity, SensorEntity):
    """Report the active user mode, including external overrides."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = MODES

    @property
    def native_value(self) -> str:
        return MODES[self.coordinator.data.mode]


class RefreshDuration(IAMEntity, SensorEntity):
    """Read the duration configured on the unit."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    @property
    def native_value(self) -> int:
        return self.coordinator.data.minutes


class RefreshRemaining(IAMEntity, SensorEntity):
    """Never display the timer of another mode as remaining Refresh time."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    @property
    def native_value(self) -> int:
        status = self.coordinator.data
        return status.seconds if status.mode == REFRESH else 0
