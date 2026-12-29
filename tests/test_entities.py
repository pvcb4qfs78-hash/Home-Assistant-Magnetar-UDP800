"""Entities, power status and wake-up."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.magnetar_udp800.const import (
    COMMANDS,
    DEFAULT_BUTTONS,
    DOMAIN,
    MEDIA_PLAYER_COMMANDS,
)
from custom_components.magnetar_udp800.ping import PingUnavailableError

from .mock_player import MAC

PLAYER = "media_player.magnetar_udp800"
REMOTE = "remote.magnetar_udp800_remote"
POWER = "button.magnetar_udp800_power_toggle"
TRAY = "button.magnetar_udp800_open_close_tray"


async def tick(hass) -> None:
    """Let ten seconds pass."""
    tick.now = getattr(tick, "now", None) or dt_util.utcnow()
    tick.now += timedelta(seconds=11)
    async_fire_time_changed(hass, tick.now)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture(autouse=True)
def _reset_tick():
    tick.now = None


async def call(hass, domain, service, entity_id, **data) -> None:
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )


async def test_every_command_reachable_from_remote(hass, setup, player) -> None:
    await call(
        hass, "remote", "send_command", REMOTE, command=list(COMMANDS), delay_secs=0
    )
    assert player.commands == list(COMMANDS.values())


async def test_remote_repeats_and_validates_first(hass, setup, player) -> None:
    await call(
        hass, "remote", "send_command", REMOTE,
        command=["up", "select"], num_repeats=2, delay_secs=0,
    )  # fmt: skip
    assert player.commands == ["NUP", "SEL", "NUP", "SEL"]
    player.commands.clear()
    with pytest.raises(ServiceValidationError):
        await call(hass, "remote", "send_command", REMOTE, command=["up", "bogus"])
    assert player.commands == []


async def test_every_button(hass, setup, player) -> None:
    registry = er.async_get(hass)
    expected = COMMANDS.keys() - MEDIA_PLAYER_COMMANDS - {"power"}
    assert len(expected) == 45
    for name in expected:
        entity_id = registry.async_get_entity_id(
            "button", DOMAIN, f"{setup.entry_id}_{name}"
        )
        player.commands.clear()
        await call(hass, "button", "press", entity_id)
        assert player.commands == [COMMANDS[name]]


async def test_power_button(hass, setup, player) -> None:
    await call(hass, "button", "press", POWER)
    assert player.commands == ["POF"]
    assert hass.states.get(PLAYER).state == "off"
    assert hass.states.get(POWER).state != "unavailable"

    await player.power_off()
    await call(hass, "button", "press", POWER)
    assert player.wake_packets
    assert player.commands == ["POF", "PON"]
    assert hass.states.get(PLAYER).state == "on"


async def test_default_buttons(hass, entry, player, ping) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert len(hass.states.async_entity_ids("button")) == len(DEFAULT_BUTTONS)


@pytest.mark.parametrize(
    ("service", "code", "data"),
    [
        ("media_play", "PLA", {}),
        ("media_pause", "PAU", {}),
        ("media_play_pause", "PLA", {}),
        ("media_stop", "STP", {}),
        ("media_next_track", "NXT", {}),
        ("media_previous_track", "PRE", {}),
        ("volume_up", "VUP", {}),
        ("volume_down", "VDN", {}),
        ("volume_mute", "MUT", {"is_volume_muted": True}),
    ],
)
async def test_media_player(hass, setup, player, service, code, data) -> None:
    await call(hass, "media_player", service, PLAYER, **data)
    assert player.commands == [code]


async def test_off_after_three_missed_pings(hass, setup, player) -> None:
    await player.power_off()
    for _ in range(2):
        await tick(hass)
        assert hass.states.get(PLAYER).state == "on"
    await tick(hass)
    assert hass.states.get(PLAYER).state == "off"
    assert hass.states.get(REMOTE).state == "off"
    assert hass.states.get(TRAY).state == "unavailable"

    await player.power_on()
    await tick(hass)
    assert hass.states.get(PLAYER).state == "on"
    assert hass.states.get(TRAY).state != "unavailable"


async def test_one_lost_ping_resets_the_count(hass, setup, player) -> None:
    for _ in range(3):
        await player.power_off()
        await tick(hass)
        await tick(hass)
        await player.power_on()
        await tick(hass)
        assert hass.states.get(PLAYER).state == "on"


async def test_setup_while_off(hass, entry, player, ping) -> None:
    await player.power_off()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(PLAYER).state == "off"


async def test_ping_impossible(hass, setup, ping) -> None:
    ping.side_effect = PingUnavailableError
    await tick(hass)
    assert hass.states.get(PLAYER).state == "unavailable"


@pytest.mark.parametrize(
    ("domain", "entity_id"), [("media_player", PLAYER), ("remote", REMOTE)]
)
async def test_turn_on_wakes(hass, entry, player, ping, domain, entity_id) -> None:
    await player.power_off()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await call(hass, domain, "turn_on", entity_id)
    assert player.wake_packets[0] == b"\xff" * 6 + bytes.fromhex("aabbccddeeff") * 16
    assert player.commands == ["PON"]
    assert hass.states.get(PLAYER).state == "on"


async def test_turn_on_fails_cleanly(hass, entry, player, ping) -> None:
    await player.power_off()
    player.wakes = False
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError, match="did not wake up"):
        await call(hass, "media_player", "turn_on", PLAYER)
    assert len(player.wake_packets) > 1
    assert hass.states.get(PLAYER).state == "off"


async def test_turn_off_ignores_lingering_pings(hass, setup, player) -> None:
    await call(hass, "media_player", "turn_off", PLAYER)
    assert player.commands == ["POF"]
    assert hass.states.get(PLAYER).state == "off"
    await tick(hass)  # The mock still answers.
    assert hass.states.get(PLAYER).state == "off"
    await player.power_off()
    await tick(hass)
    await player.power_on()
    await tick(hass)
    assert hass.states.get(PLAYER).state == "on"


async def test_turn_off_grace_expires(hass, setup, player) -> None:
    with patch("custom_components.magnetar_udp800.coordinator.POWER_OFF_GRACE", 0):
        await call(hass, "media_player", "turn_off", PLAYER)
    await tick(hass)
    assert hass.states.get(PLAYER).state == "on"


async def test_commands_while_off(hass, setup, player) -> None:
    await player.power_off()
    with pytest.raises(HomeAssistantError, match="cannot be reached"):
        await call(hass, "media_player", "media_play", PLAYER)
    with pytest.raises(HomeAssistantError, match="cannot be reached"):
        await call(hass, "media_player", "turn_off", PLAYER)
    for _ in range(3):
        await tick(hass)
    await call(hass, "media_player", "turn_off", PLAYER)


async def test_device_and_unload(hass, setup) -> None:
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), setup.entry_id)
    assert device.connections == {("mac", MAC)}
    assert device.manufacturer == "Magnetar"
    assert await hass.config_entries.async_unload(setup.entry_id)
    assert setup.state is ConfigEntryState.NOT_LOADED
