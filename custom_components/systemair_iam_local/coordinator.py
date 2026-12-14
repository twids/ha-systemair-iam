"""Share one snapshot between entities and serialize access to each IAM."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import Client, CommunicationError, LockedError, Status, UnconfirmedError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
type IAMConfigEntry = ConfigEntry[IAMCoordinator]


class IAMCoordinator(DataUpdateCoordinator[Status]):
    """Poll every 30 seconds and publish only observed state."""

    config_entry: IAMConfigEntry

    def __init__(self, hass: HomeAssistant, entry: IAMConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=30),
            always_update=False,
        )
        self.client = Client(entry.data[CONF_HOST])
        self._io_lock = asyncio.Lock()

    async def _async_update_data(self) -> Status:
        async with self._io_lock:
            try:
                return await self.hass.async_add_executor_job(self.client.read)
            except CommunicationError as err:
                raise UpdateFailed(
                    translation_domain=DOMAIN, translation_key="connection"
                ) from err

    async def async_command(self, action: str) -> None:
        """Keep the lock until the worker finishes, even if a caller cancels."""
        await asyncio.shield(self.hass.async_create_task(self._async_command(action)))

    async def _async_command(self, action: str) -> None:
        # Never queue a second command behind an operation in progress.
        if self._io_lock.locked():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="busy"
            )
        async with self._io_lock:
            try:
                status = await self.hass.async_add_executor_job(
                    self.client.apply, action
                )
            except (LockedError, UnconfirmedError) as err:
                if err.status is not None:
                    self.async_set_updated_data(err.status)
                else:
                    self.async_set_update_error(err)
                if isinstance(err, LockedError):
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="locked"
                    ) from err
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="unconfirmed"
                ) from err
            except CommunicationError as err:
                self.async_set_update_error(err)
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="connection"
                ) from err
            self.async_set_updated_data(status)
