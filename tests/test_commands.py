"""The command table and the wire format."""

import json
import re
from pathlib import Path

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.magnetar_udp800.client import (
    MagnetarClient,
    MagnetarConnectionError,
)
from custom_components.magnetar_udp800.const import (
    COMMANDS,
    DEFAULT_BUTTONS,
    MEDIA_PLAYER_COMMANDS,
)
from custom_components.magnetar_udp800.remote import resolve_command

from .mock_player import HOST

ROOT = Path(__file__).parent.parent
COMPONENT = ROOT / "custom_components" / "magnetar_udp800"


def test_table_matches_original_yaml() -> None:
    yaml = (ROOT / "magnetar_commands.yaml").read_text()
    original = dict(re.findall(r"^magnetar_(\w+)\s*:.*?'#(\w{3})\\r\\n'", yaml, re.M))
    assert len(original) == 56
    assert original == COMMANDS


def test_buttons_have_names_and_icons() -> None:
    keys = {
        f"number_{name}" if name.isdigit() else name
        for name in COMMANDS.keys() - MEDIA_PLAYER_COMMANDS
    }
    names = json.loads((COMPONENT / "translations/en.json").read_text())
    icons = json.loads((COMPONENT / "icons.json").read_text())
    assert names["entity"]["button"].keys() == keys
    assert icons["entity"]["button"].keys() == keys
    assert DEFAULT_BUTTONS <= COMMANDS.keys() - MEDIA_PLAYER_COMMANDS


@pytest.mark.parametrize(("name", "code"), COMMANDS.items())
def test_command_spellings(name: str, code: str) -> None:
    for value in (name, f"magnetar_{name}", code, f"#{code}", code.lower()):
        assert COMMANDS[resolve_command(value)] == code


@pytest.mark.parametrize("value", ["", "APP", "#", "QPW", "tray\r\n#POF"])
def test_unknown_commands_rejected(value: str) -> None:
    with pytest.raises(ServiceValidationError):
        resolve_command(value)


async def test_wire_format(player) -> None:
    await MagnetarClient(HOST).async_send("EJT")
    assert player.raw == b"#EJT\r\n"


async def test_no_reply_is_not_an_error(player) -> None:
    player.reply = None
    await MagnetarClient(HOST).async_send("EJT")
    assert player.commands == ["EJT"]


async def test_dropped_connection(player) -> None:
    player.reset = True
    with pytest.raises(MagnetarConnectionError):
        await MagnetarClient(HOST).async_send("EJT")


async def test_player_off(player) -> None:
    await player.power_off()
    with pytest.raises(MagnetarConnectionError):
        await MagnetarClient(HOST).async_send("EJT")


async def test_check_connection_sends_nothing(player) -> None:
    await MagnetarClient(HOST).async_check_connection()
    assert player.raw == b""
