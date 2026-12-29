"""Find players and their MAC addresses on the local network."""

from __future__ import annotations

import asyncio
import logging
import re
import socket
from functools import partial
from ipaddress import IPv4Address

from getmac import get_mac_address
from homeassistant.components import network
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import format_mac

_LOGGER = logging.getLogger(__name__)

SSDP_TARGET = ("239.255.255.250", 1900)
SEARCH_BURSTS = 2
SEARCH_WAIT = 1.5
_SEARCH = (
    b"M-SEARCH * HTTP/1.1\r\n"
    b"HOST: 239.255.255.250:1900\r\n"
    b'MAN: "ssdp:discover"\r\n'
    b"MX: 1\r\n"
    b"ST: ssdp:all\r\n\r\n"
)
_MAC = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")


def normalize_mac(value: str | None) -> str | None:
    """Return a MAC address as aa:bb:cc:dd:ee:ff, or None if it is not usable."""
    mac = format_mac((value or "").strip())
    if not _MAC.fullmatch(mac) or mac in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
        return None
    return mac


async def async_get_mac(hass: HomeAssistant, host: str) -> str | None:
    """Look up a host's MAC address in the ARP table."""
    try:
        IPv4Address(host)
    except ValueError:
        lookup = partial(get_mac_address, hostname=host)
    else:
        lookup = partial(get_mac_address, ip=host)
    return normalize_mac(await hass.async_add_executor_job(lookup))


class _SearchProtocol(asyncio.DatagramProtocol):
    """Collect the addresses of devices that identify as Magnetar."""

    def __init__(self, found: set[str]) -> None:
        self._found = found

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if b"magnetar" in data.lower():
            self._found.add(addr[0])

    def error_received(self, exc: Exception) -> None:
        _LOGGER.debug("SSDP search error: %s", exc)


async def async_discover(hass: HomeAssistant) -> list[str]:
    """Return the IP addresses of players that answer an SSDP search."""
    loop = asyncio.get_running_loop()
    found: set[str] = set()
    transports: list[asyncio.DatagramTransport] = []
    try:
        for source in await network.async_get_enabled_source_ips(hass):
            if not isinstance(source, IPv4Address) or source.is_loopback:
                continue
            try:
                transport, _ = await loop.create_datagram_endpoint(
                    lambda: _SearchProtocol(found),
                    local_addr=(str(source), 0),
                    family=socket.AF_INET,
                )
            except OSError as err:
                _LOGGER.debug("Cannot search from %s: %s", source, err)
                continue
            transports.append(transport)
        if transports:
            for _ in range(SEARCH_BURSTS):
                for transport in transports:
                    transport.sendto(_SEARCH, SSDP_TARGET)
                await asyncio.sleep(SEARCH_WAIT)
    finally:
        for transport in transports:
            transport.close()
    return sorted(found)
