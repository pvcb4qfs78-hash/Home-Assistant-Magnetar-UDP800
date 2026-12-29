"""Non-blocking ping that does not need root."""

from __future__ import annotations

import asyncio
import contextlib

from icmplib import ICMPLibError, SocketPermissionError, async_ping

PING_TIMEOUT = 2


class PingUnavailableError(Exception):
    """This system offers no way to send a ping."""


class Pinger:
    """Ping a host with the least privileged method that works.

    Order: unprivileged ICMP socket, raw ICMP socket, system ``ping`` command.
    """

    def __init__(self, host: str) -> None:
        """Initialize the pinger."""
        self._host = host
        self._methods = [
            lambda: self._async_icmp(privileged=False),
            lambda: self._async_icmp(privileged=True),
            self._async_command,
        ]

    async def async_ping(self) -> bool:
        """Return True if the host answered one ping."""
        while self._methods:
            try:
                return await self._methods[0]()
            except SocketPermissionError, FileNotFoundError, PermissionError:
                self._methods.pop(0)
        raise PingUnavailableError("No permitted way to send a ping")

    async def _async_icmp(self, *, privileged: bool) -> bool:
        try:
            result = await async_ping(
                self._host, count=1, timeout=PING_TIMEOUT, privileged=privileged
            )
        except SocketPermissionError:
            raise
        except ICMPLibError, OSError:
            return False
        return result.is_alive

    async def _async_command(self) -> bool:
        process = await asyncio.create_subprocess_exec(
            "ping",
            "-n",
            "-q",
            "-c1",
            f"-W{PING_TIMEOUT}",
            self._host,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(PING_TIMEOUT + 2):
                return await process.wait() == 0
        except TimeoutError:
            return False
        finally:
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
                await process.wait()
