"""Ping fallbacks and the SSDP search."""

import asyncio
from ipaddress import IPv4Address
from unittest.mock import AsyncMock, Mock, patch

import pytest
from icmplib import SocketPermissionError

from custom_components.magnetar_udp800 import discovery
from custom_components.magnetar_udp800.ping import Pinger, PingUnavailableError

from .conftest import BASE
from .mock_player import HOST


async def test_unprivileged_ping_first() -> None:
    with patch(
        f"{BASE}.ping.async_ping", AsyncMock(return_value=Mock(is_alive=True))
    ) as icmp:
        assert await Pinger(HOST).async_ping()
    assert icmp.await_args.kwargs["privileged"] is False


async def test_falls_back_to_ping_command_and_remembers() -> None:
    process = Mock(returncode=0, wait=AsyncMock(return_value=0))
    with (
        patch(
            f"{BASE}.ping.async_ping",
            AsyncMock(side_effect=SocketPermissionError(False)),
        ) as icmp,
        patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)),
    ):
        pinger = Pinger(HOST)
        assert await pinger.async_ping()
        assert await pinger.async_ping()
        process.wait.return_value = 1
        assert not await pinger.async_ping()
    assert icmp.await_count == 2


async def test_no_ping_method() -> None:
    with (
        patch(
            f"{BASE}.ping.async_ping",
            AsyncMock(side_effect=SocketPermissionError(False)),
        ),
        patch(
            "asyncio.create_subprocess_exec", AsyncMock(side_effect=FileNotFoundError)
        ),
        pytest.raises(PingUnavailableError),
    ):
        await Pinger(HOST).async_ping()


@pytest.mark.parametrize(
    ("server", "found"), [("Linux UPnP/1.0 MAGNETAR", [HOST]), ("Other", [])]
)
async def test_ssdp_search(hass, server, found) -> None:
    class Responder(asyncio.DatagramProtocol):
        def connection_made(self, transport):
            self.transport = transport

        def datagram_received(self, data, addr):
            assert data.startswith(b"M-SEARCH")
            self.transport.sendto(
                f"HTTP/1.1 200 OK\r\nSERVER: {server}\r\n\r\n".encode(), addr
            )

    transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
        Responder, local_addr=(HOST, 0)
    )
    source = Mock(spec=IPv4Address, is_loopback=False)
    source.__str__ = lambda self: HOST
    try:
        with (
            patch.object(
                discovery, "SSDP_TARGET", transport.get_extra_info("sockname")
            ),
            patch.object(discovery, "SEARCH_WAIT", 0.05),
            patch(
                "homeassistant.components.network.async_get_enabled_source_ips",
                AsyncMock(return_value=[source]),
            ),
        ):
            assert await discovery.async_discover(hass) == found
    finally:
        transport.close()
