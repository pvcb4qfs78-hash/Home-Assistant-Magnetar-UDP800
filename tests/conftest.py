"""Fixtures."""

from __future__ import annotations

from ipaddress import IPv4Address
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_HOST, CONF_MAC
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.magnetar_udp800.const import DOMAIN

from .mock_player import HOST, MAC, MockPlayer

BASE = "custom_components.magnetar_udp800"


@pytest.fixture(autouse=True)
def _integration(enable_custom_integrations, socket_enabled, mock_network):
    """Load the custom integration and allow sockets to the mock player."""


@pytest.fixture
def mock_network():
    """Keep network lookups on the loopback interface."""
    with (
        patch(
            "homeassistant.components.network.async_get_ipv4_broadcast_addresses",
            AsyncMock(return_value={IPv4Address(HOST)}),
        ),
        patch(f"{BASE}.config_flow.async_discover", AsyncMock(return_value=[])),
        patch(f"{BASE}.config_flow.async_get_mac", AsyncMock(return_value=MAC)),
    ):
        yield


@pytest.fixture
async def player():
    """Run a mock player and point the client at it."""
    mock = MockPlayer()
    await mock.start()
    with (
        patch(f"{BASE}.client.PORT", mock.port),
        patch(f"{BASE}.client.WOL_PORT", mock.wol_port),
        patch(f"{BASE}.client.REPLY_TIMEOUT", 0.05),
        patch(f"{BASE}.client.WAKE_RETRY_INTERVAL", 0.05),
        patch(f"{BASE}.client.WAKE_TIMEOUT", 1.0),
    ):
        yield mock
    await mock.stop()


@pytest.fixture
def ping(player):
    """Answer pings while the mock player is on."""

    async def _ping(self) -> bool:
        return player.is_on

    with patch(f"{BASE}.coordinator.Pinger.async_ping", autospec=True) as mock:
        mock.side_effect = _ping
        yield mock


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    """Return a config entry."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Magnetar UDP800",
        unique_id=MAC,
        data={CONF_HOST: HOST, CONF_MAC: MAC},
    )
    config_entry.add_to_hass(hass)
    return config_entry


@pytest.fixture
async def setup(hass, entry, player, ping) -> MockConfigEntry:
    """Set up the integration with every button enabled."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default", True
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry
