"""Buttons for commands that the media player entity does not offer."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import COMMANDS, DEFAULT_BUTTONS, MEDIA_PLAYER_COMMANDS
from .coordinator import MagnetarConfigEntry, MagnetarCoordinator
from .entity import MagnetarEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MagnetarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities(
        (MagnetarPowerButton if command == "power" else MagnetarButton)(
            entry.runtime_data, command
        )
        for command in COMMANDS
        if command not in MEDIA_PLAYER_COMMANDS
    )


class MagnetarButton(MagnetarEntity, ButtonEntity):
    """A button that sends one command."""

    def __init__(self, coordinator: MagnetarCoordinator, command: str) -> None:
        """Initialize the button."""
        super().__init__(coordinator, command)
        self._command = command
        self._attr_translation_key = (
            f"number_{command}" if command.isdigit() else command
        )
        self._attr_entity_registry_enabled_default = command in DEFAULT_BUTTONS

    @property
    def available(self) -> bool:
        """The player only accepts commands while it is on."""
        return super().available and self.coordinator.data

    async def async_press(self) -> None:
        """Send the command."""
        await self.coordinator.async_command(self._command)


class MagnetarPowerButton(MagnetarButton):
    """One button that turns the player on or off.

    #POW cannot reach a player that is off, so this uses the same wake-up and
    power off as the media player instead.
    """

    @property
    def available(self) -> bool:
        """Stay available while the player is off, to be able to wake it."""
        return self.coordinator.last_update_success

    async def async_press(self) -> None:
        """Turn the player off if it is on, and on if it is off."""
        if self.coordinator.data:
            await self.coordinator.async_turn_off()
        else:
            await self.coordinator.async_turn_on()
