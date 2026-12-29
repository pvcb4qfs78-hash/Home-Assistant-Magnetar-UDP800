"""Remote entity that can send every command."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    DEFAULT_NUM_REPEATS,
    RemoteEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import COMMANDS, DOMAIN
from .coordinator import MagnetarConfigEntry, MagnetarCoordinator
from .entity import MagnetarEntity

PARALLEL_UPDATES = 0

_NAMES_BY_CODE = {code.lower(): name for name, code in COMMANDS.items()}


def resolve_command(value: str) -> str:
    """Accept "tray", "magnetar_tray", "EJT" or "#EJT"."""
    key = value.strip().lower().removeprefix("magnetar_")
    if key in COMMANDS:
        return key
    if name := _NAMES_BY_CODE.get(key.removeprefix("#")):
        return name
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="unknown_command",
        translation_placeholders={"command": value},
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MagnetarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the remote."""
    async_add_entities([MagnetarRemote(entry.runtime_data)])


class MagnetarRemote(MagnetarEntity, RemoteEntity):
    """The remote control."""

    _attr_translation_key = "remote"

    def __init__(self, coordinator: MagnetarCoordinator) -> None:
        """Initialize the remote."""
        super().__init__(coordinator, "remote")

    @property
    def is_on(self) -> bool:
        """Return True while the player is on."""
        return self.coordinator.data

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Wake the player and turn it on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the player off."""
        await self.coordinator.async_turn_off()

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """Send commands, after checking that all of them exist."""
        names = [resolve_command(value) for value in command]
        delay = kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS)
        sequence = names * kwargs.get(ATTR_NUM_REPEATS, DEFAULT_NUM_REPEATS)
        for index, name in enumerate(sequence):
            if index:
                await asyncio.sleep(delay)
            await self.coordinator.async_command(name)
