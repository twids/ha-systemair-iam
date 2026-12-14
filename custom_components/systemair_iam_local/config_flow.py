"""Set up a local IAM without discovery or external services."""

from ipaddress import ip_address, ip_network
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST

from .client import Client, CommunicationError
from .const import DOMAIN, NAME

LAN_NETWORKS = tuple(
    ip_network(cidr)
    for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)


def normalize_host(value: str) -> str:
    """Accept only private IP literals, without credentials, ports or paths."""
    address = ip_address(value.strip())
    if "%" in value or not any(address in network for network in LAN_NETWORKS):
        raise ValueError("Expected a private IP address")
    return str(address)


class IAMConfigFlow(ConfigFlow, domain=DOMAIN):
    """Use the host to detect duplicates, never as a permanent hardware ID."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check status without sending a command."""
        return await self._async_form("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Keep entity identifiers stable when the device address changes."""
        return await self._async_form("reconfigure", user_input)

    async def _async_form(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        current = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                host = normalize_host(user_input[CONF_HOST])
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                data = {CONF_HOST: host}
                self._async_abort_entries_match(data)
                try:
                    await self.hass.async_add_executor_job(Client(host).read)
                except CommunicationError:
                    errors["base"] = "cannot_connect"
                else:
                    # Another setup might have completed during the network read.
                    self._async_abort_entries_match(data)
                    title = f"{NAME} ({host})"
                    if current is not None:
                        return self.async_update_reload_and_abort(
                            current, title=title, data_updates=data
                        )
                    return self.async_create_entry(title=title, data=data)

        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required(CONF_HOST): str}),
            user_input or (current.data if current is not None else None),
        )
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)
