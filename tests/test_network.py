"""Ping fallbacks and the network search."""

import json
from pathlib import Path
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


async def test_discover_by_mac_prefix(hass, tmp_path) -> None:
    arp = tmp_path / "arp"
    arp.write_text(
        "IP address       HW type     Flags       HW address            Mask     Device\n"
        "192.0.2.10       0x1         0x2         f0:87:7f:01:02:03     *        end0\n"
        "192.0.2.11       0x1         0x2         aa:bb:cc:dd:ee:ff     *        end0\n"
        "192.0.2.12       0x1         0x0         00:00:00:00:00:00     *        end0\n"
    )
    adapter = {"enabled": True, "ipv4": [{"address": HOST, "network_prefix": 30}]}
    with (
        patch.object(discovery, "ARP_TABLE", arp),
        patch.object(discovery, "ARP_WAIT", 0),
        patch(
            "homeassistant.components.network.async_get_adapters",
            AsyncMock(return_value=[adapter]),
        ),
    ):
        assert await discovery.async_discover(hass) == ["192.0.2.10"]
        with patch.object(discovery, "ARP_TABLE", tmp_path / "missing"):
            assert await discovery.async_discover(hass) == []


def test_manifest_uses_the_same_prefix() -> None:
    manifest = json.loads(
        Path(discovery.__file__).with_name("manifest.json").read_text()
    )
    prefix = discovery.MAGNETAR_PREFIX.replace(":", "").upper()
    assert {"macaddress": f"{prefix}*"} in manifest["dhcp"]
