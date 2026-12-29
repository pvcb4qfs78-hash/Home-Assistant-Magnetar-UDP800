"""Power status and command handling for the Magnetar UDP800."""

from __future__ import annotations

import logging

from homeassistant.components import network
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import MagnetarClient, MagnetarConnectionError
from .const import (
    COMMANDS,
    DOMAIN,
    MISSED_PINGS_FOR_OFF,
    PING_INTERVAL,
    POWER_OFF_GRACE,
)
from .ping import Pinger, PingUnavailableError

_LOGGER = logging.getLogger(__name__)

type MagnetarConfigEntry = ConfigEntry[MagnetarCoordinator]


class MagnetarCoordinator(DataUpdateCoordinator[bool]):
    """Ping the player; the data is True while it is on."""

    config_entry: MagnetarConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MagnetarConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=PING_INTERVAL,
        )
        self.host: str = entry.data[CONF_HOST]
        self.mac: str = entry.data[CONF_MAC]
        self.client = MagnetarClient(self.host)
        self._pinger = Pinger(self.host)
        self._missed = 0
        self._ignore_pings_until: float | None = None

    async def _async_update_data(self) -> bool:
        try:
            alive = await self._pinger.async_ping()
        except PingUnavailableError as err:
            raise UpdateFailed(str(err)) from err

        if alive:
            self._missed = 0
            if self._ignore_pings_until is not None:
                if self.hass.loop.time() < self._ignore_pings_until:
                    return False
                self._ignore_pings_until = None
            return True

        # Once it has left the network, the next reply means it is on again.
        self._ignore_pings_until = None
        self._missed += 1
        return bool(self.data) and self._missed < MISSED_PINGS_FOR_OFF

    def _set_power(self, is_on: bool) -> None:
        self._missed = 0
        self._ignore_pings_until = (
            None if is_on else self.hass.loop.time() + POWER_OFF_GRACE
        )
        self.async_set_updated_data(is_on)

    def _unreachable(self, key: str) -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"host": self.host},
        )

    async def async_command(self, name: str) -> None:
        """Send a command by its name in COMMANDS."""
        try:
            await self.client.async_send(COMMANDS[name])
        except MagnetarConnectionError as err:
            raise self._unreachable("unreachable") from err

    async def async_turn_on(self) -> None:
        """Wake the player with Wake-on-LAN and turn it on."""
        addresses = {"255.255.255.255"}
        addresses.update(
            str(address)
            for address in await network.async_get_ipv4_broadcast_addresses(self.hass)
        )
        try:
            await self.client.async_wake(self.mac, sorted(addresses))
        except MagnetarConnectionError as err:
            raise self._unreachable("wake_failed") from err
        self._set_power(True)

    async def async_turn_off(self) -> None:
        """Turn the player off."""
        try:
            await self.client.async_send(COMMANDS["off"])
        except MagnetarConnectionError as err:
            if self.data:
                raise self._unreachable("unreachable") from err
            return  # Already off.
        self._set_power(False)
