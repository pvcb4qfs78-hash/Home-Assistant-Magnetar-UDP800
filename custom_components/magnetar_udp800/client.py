"""Network client for the Magnetar UDP800.

Commands are ``#XXX`` followed by CR LF on TCP port 8102, one connection per
command, as in the original sendto_ip.sh script.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
from collections.abc import Iterable

from .const import PORT

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 3.0
REPLY_TIMEOUT = 0.5

WAKE_TIMEOUT = 60.0
WAKE_RETRY_INTERVAL = 2.0
WOL_PORT = 9


class MagnetarConnectionError(Exception):
    """The player could not be reached."""


def build_magic_packet(mac: str) -> bytes:
    """Build a Wake-on-LAN packet from a colon-separated MAC address."""
    return b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16


async def async_send_magic_packet(mac: str, broadcast_addresses: Iterable[str]) -> None:
    """Broadcast a Wake-on-LAN packet.

    It has to be a broadcast: a sleeping player does not answer ARP, so nothing
    can be sent to its own IP address.
    """
    packet = build_magic_packet(mac)
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        asyncio.DatagramProtocol,
        family=socket.AF_INET,
        allow_broadcast=True,
    )
    try:
        for address in broadcast_addresses:
            transport.sendto(packet, (address, WOL_PORT))
    finally:
        transport.close()


class MagnetarClient:
    """Send commands to the player."""

    def __init__(self, host: str) -> None:
        """Initialize the client."""
        self.host = host
        self.port = PORT
        self._lock = asyncio.Lock()

    async def _async_open(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                return await asyncio.open_connection(self.host, self.port)
        except (OSError, UnicodeError) as err:  # TimeoutError is an OSError
            raise MagnetarConnectionError(
                f"Cannot connect to {self.host}:{self.port}"
            ) from err

    @staticmethod
    async def _async_close(writer: asyncio.StreamWriter) -> None:
        writer.close()
        with contextlib.suppress(OSError):
            async with asyncio.timeout(1):
                await writer.wait_closed()

    async def async_check_connection(self) -> None:
        """Check that the control port opens, without sending anything."""
        async with self._lock:
            _, writer = await self._async_open()
            await self._async_close(writer)

    async def async_send(self, code: str) -> None:
        """Send one command code."""
        async with self._lock:
            reader, writer = await self._async_open()
            try:
                writer.write(f"#{code}\r\n".encode("ascii"))
                await writer.drain()
                # Give the player time to take the command before closing. The
                # reply is only logged: some commands may not be answered.
                try:
                    async with asyncio.timeout(REPLY_TIMEOUT):
                        reply = await reader.read(256)
                    _LOGGER.debug("Sent #%s, reply: %r", code, reply)
                except TimeoutError:
                    _LOGGER.debug("Sent #%s, no reply", code)
            except OSError as err:
                raise MagnetarConnectionError(
                    f"Connection to {self.host} lost while sending #{code}"
                ) from err
            finally:
                await self._async_close(writer)

    async def async_wake(self, mac: str, broadcast_addresses: Iterable[str]) -> None:
        """Wake the player, wait until it accepts connections and send #PON."""
        addresses = list(broadcast_addresses)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + WAKE_TIMEOUT
        while True:
            try:
                await async_send_magic_packet(mac, addresses)
            except OSError as err:
                _LOGGER.debug("Could not send Wake-on-LAN packet: %s", err)
            try:
                await self.async_send("PON")
            except MagnetarConnectionError:
                if loop.time() >= deadline:
                    raise
            else:
                return
            await asyncio.sleep(WAKE_RETRY_INTERVAL)
