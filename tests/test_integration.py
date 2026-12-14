"""Exercise the Home Assistant config flow, entities and services with a fake IAM."""

import asyncio
from dataclasses import replace
from threading import Event
from unittest.mock import call, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.systemair_iam_local.client import (
    Client,
    CommunicationError,
    LockedError,
    Status,
    UnconfirmedError,
)
from custom_components.systemair_iam_local.const import DOMAIN

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("enable_custom_integrations"),
]

# Synthetic input for the local-address validator. No network calls are made.
CONFIG = {CONF_HOST: "10.77.88.99"}
MANUAL = Status(mode=1, level=3, minutes=20, fallback=1, seconds=0)


async def configure(hass: HomeAssistant) -> config_entries.ConfigEntry:
    """Run the user flow and wait for platform setup."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=CONFIG.copy()
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is config_entries.ConfigEntryState.LOADED
    return entry


def entity_id(
    hass: HomeAssistant, entry: config_entries.ConfigEntry, platform: str, key: str
) -> str:
    """Use registry IDs so translated entity names do not affect tests."""
    registered = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert registered is not None
    assert hass.states.get(registered) is not None
    return registered


async def test_user_flow(hass: HomeAssistant) -> None:
    """Reject malformed input before connecting, then let the user retry."""
    flow = hass.config_entries.flow
    context = {"source": config_entries.SOURCE_USER}
    with patch.object(Client, "read") as read, patch.object(Client, "apply") as apply:
        form = await flow.async_init(DOMAIN, context=context)
        assert form["type"] is FlowResultType.FORM
        form = await flow.async_configure(
            form["flow_id"], {CONF_HOST: "https://invalid.example/path"}
        )
        assert form["errors"][CONF_HOST] == "invalid_host"
        read.assert_not_called()

        read.side_effect = CommunicationError()
        form = await flow.async_configure(form["flow_id"], CONFIG.copy())
        assert form["errors"]["base"] == "cannot_connect"

        read.side_effect = None
        read.return_value = MANUAL
        result = await flow.async_configure(form["flow_id"], CONFIG.copy())
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_HOST] == CONFIG[CONF_HOST]
        await hass.async_block_till_done()

        duplicate = await flow.async_init(DOMAIN, context=context, data=CONFIG.copy())
        assert duplicate["type"] is FlowResultType.ABORT
        assert duplicate["reason"] == "already_configured"
        apply.assert_not_called()


async def test_controls_and_unload(hass: HomeAssistant) -> None:
    """Drive real HA services and verify that readback updates all platforms."""
    low = replace(MANUAL, level=2)
    refresh = replace(low, mode=3, seconds=900)
    with (
        patch.object(Client, "read", return_value=MANUAL) as read,
        patch.object(Client, "apply", side_effect=[low, refresh, low]) as apply,
    ):
        entry = await configure(hass)
        mode = entity_id(hass, entry, "sensor", "mode")
        duration = entity_id(hass, entry, "sensor", "refresh_duration")
        remaining = entity_id(hass, entry, "sensor", "refresh_remaining")
        fallback = entity_id(hass, entry, "binary_sensor", "manual_fallback")
        speed = entity_id(hass, entry, "select", "manual_level")
        start = entity_id(hass, entry, "button", "refresh")
        resume = entity_id(hass, entry, "button", "resume")

        assert hass.states.is_state(mode, "manual")
        assert float(hass.states.get(duration).state) == MANUAL.minutes
        assert hass.states.is_state(fallback, STATE_ON)
        assert hass.states.is_state(speed, "normal")
        assert not hass.states.is_state(start, STATE_UNAVAILABLE)
        assert hass.states.is_state(resume, STATE_UNAVAILABLE)
        apply.assert_not_called()

        read.return_value = low
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": speed, "option": "low"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(speed, "low")

        read.return_value = refresh
        await hass.services.async_call(
            "button", "press", {"entity_id": start}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(mode, "refresh")
        assert float(hass.states.get(remaining).state) == refresh.seconds
        assert hass.states.is_state(speed, STATE_UNAVAILABLE)
        assert hass.states.is_state(start, STATE_UNAVAILABLE)
        assert not hass.states.is_state(resume, STATE_UNAVAILABLE)

        read.return_value = low
        await hass.services.async_call(
            "button", "press", {"entity_id": resume}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(mode, "manual")
        assert hass.states.is_state(speed, "low")
        assert hass.states.is_state(resume, STATE_UNAVAILABLE)

        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is config_entries.ConfigEntryState.NOT_LOADED
        assert apply.call_args_list == [call("low"), call("refresh"), call("resume")]


async def test_reconfigure_preserves_identity(hass: HomeAssistant) -> None:
    """Changing the local address should keep the same device controls."""
    with (
        patch.object(Client, "read", return_value=MANUAL),
        patch.object(Client, "apply") as apply,
    ):
        entry = await configure(hass)
        speed = entity_id(hass, entry, "select", "manual_level")
        new_host = "fd00::7"
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
            data={CONF_HOST: new_host},
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
        assert entry.data[CONF_HOST] == new_host
        assert entry.runtime_data.client.host == new_host
        assert entity_id(hass, entry, "select", "manual_level") == speed
        apply.assert_not_called()


async def test_rejected_action_updates_state(hass: HomeAssistant) -> None:
    """An external change between polling and a command must be reflected."""
    with (
        patch.object(Client, "read", return_value=MANUAL),
        patch.object(
            Client, "apply", side_effect=LockedError(replace(MANUAL, mode=3))
        ) as apply,
    ):
        entry = await configure(hass)
        mode = entity_id(hass, entry, "sensor", "mode")
        speed = entity_id(hass, entry, "select", "manual_level")
        with pytest.raises(ServiceValidationError):
            await entry.runtime_data.async_command("high")
        apply.assert_called_once_with("high")
        assert hass.states.is_state(mode, "refresh")
        assert hass.states.is_state(speed, STATE_UNAVAILABLE)


async def test_unconfirmed_action_recovers_by_reading(hass: HomeAssistant) -> None:
    """When no readback succeeds, await a new poll and never replay the write."""
    with (
        patch.object(Client, "read", return_value=MANUAL) as read,
        patch.object(Client, "apply", side_effect=UnconfirmedError()) as apply,
    ):
        entry = await configure(hass)
        speed = entity_id(hass, entry, "select", "manual_level")
        with pytest.raises(HomeAssistantError):
            await entry.runtime_data.async_command("high")
        assert hass.states.is_state(speed, STATE_UNAVAILABLE)
        read.return_value = replace(MANUAL, level=4)
        await entry.runtime_data.async_refresh()
        assert hass.states.is_state(speed, "high")
        apply.assert_called_once_with("high")


async def test_busy_rejects_overlapping_commands(hass: HomeAssistant) -> None:
    """A second click cannot queue another write while the first is running."""
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()
    actions = []

    # The HA test harness executes Mock instances inline. A regular method
    # runs in the real executor, leaving the event loop free for the second call.
    def wait_for_readback(self: Client, action: str) -> Status:
        actions.append(action)
        loop.call_soon_threadsafe(started.set)
        assert release.wait(5)
        return replace(MANUAL, level=4)

    with (
        patch.object(Client, "read", return_value=MANUAL),
        patch.object(Client, "apply", new=wait_for_readback),
    ):
        entry = await configure(hass)
        command = entry.runtime_data.async_command
        first = hass.async_create_task(command("high"))
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            with pytest.raises(ServiceValidationError):
                await command("low")
        finally:
            release.set()
            await first
        assert actions == ["high"]


@pytest.mark.parametrize(
    "snapshot",
    [
        replace(MANUAL, mode=5),
        replace(MANUAL, level=0),
        replace(MANUAL, mode=3, fallback=0),
    ],
)
async def test_protected_states(hass: HomeAssistant, snapshot: Status) -> None:
    """Keep monitoring active while all unsafe controls are unavailable."""
    with (
        patch.object(Client, "read", return_value=snapshot),
        patch.object(Client, "apply") as apply,
    ):
        entry = await configure(hass)
        mode = entity_id(hass, entry, "sensor", "mode")
        assert not hass.states.is_state(mode, STATE_UNAVAILABLE)
        for platform, key in [
            ("select", "manual_level"),
            ("button", "refresh"),
            ("button", "resume"),
        ]:
            assert hass.states.is_state(
                entity_id(hass, entry, platform, key), STATE_UNAVAILABLE
            )
        apply.assert_not_called()
