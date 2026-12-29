"""Find players and their MAC addresses on the local network."""

from __future__ import annotations

import asyncio
import logging
import re
import socket
from functools import partial
from ipaddress import IPv4Address, ip_network
from pathlib import Path

from getmac import get_mac_address
from homeassistant.components import network
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import format_mac

_LOGGER = logging.getLogger(__name__)

# Registered to Magnetar Technology Shenzhen Co., Ltd. The manifest has the same
# prefix, so that Home Assistant can also discover players by itself.
MAGNETAR_PREFIX = "f0:87:7f:"

ARP_TABLE = Path("/proc/net/arp")
ARP_WAIT = 1.5
DISCARD_PORT = 9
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


async def _async_fill_arp_table(hass: HomeAssistant) -> None:
    """Send an empty packet to each local address, so the system looks up its MAC."""
    transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
        asyncio.DatagramProtocol, family=socket.AF_INET
    )
    try:
        for adapter in await network.async_get_adapters(hass):
            if not adapter["enabled"]:
                continue
            for ip in adapter["ipv4"]:
                # At most 254 addresses, also on larger networks.
                prefix = max(ip["network_prefix"], 24)
                for host in ip_network(f"{ip['address']}/{prefix}", False).hosts():
                    transport.sendto(b"", (str(host), DISCARD_PORT))
        await asyncio.sleep(ARP_WAIT)
    finally:
        transport.close()


def _read_players() -> list[str]:
    """Return the addresses in the ARP table that belong to Magnetar players."""
    players = []
    for line in ARP_TABLE.read_text(encoding="ascii").splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 4 and fields[3].lower().startswith(MAGNETAR_PREFIX):
            players.append(fields[0])
    return sorted(set(players))


async def async_discover(hass: HomeAssistant) -> list[str]:
    """Return the IP addresses of Magnetar players on the local network."""
    try:
        await _async_fill_arp_table(hass)
        return await hass.async_add_executor_job(_read_players)
    except OSError as err:
        _LOGGER.debug("Cannot search for players: %s", err)
        return []
