"""Setup, discovery and address changes."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.magnetar_udp800.const import DOMAIN
from custom_components.magnetar_udp800.discovery import normalize_mac

from .conftest import BASE
from .mock_player import HOST, MAC

NEW_MAC = "11:22:33:44:55:66"


@pytest.fixture(autouse=True)
def _ping(ping):
    """Never send real pings."""


async def start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def submit(hass, result, data):
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    return result


async def test_manual(hass, player) -> None:
    result = await start(hass)
    assert result["step_id"] == "manual"
    result = await submit(hass, result, {CONF_HOST: f" {HOST} "})
    assert result["type"] == "create_entry"
    assert result["data"] == {CONF_HOST: HOST, CONF_MAC: MAC}
    assert result["result"].unique_id == MAC
    assert player.raw == b""


async def test_discovered(hass, player) -> None:
    with patch(f"{BASE}.config_flow.async_discover", AsyncMock(return_value=[HOST])):
        result = await start(hass)
    assert result["step_id"] == "discovered"
    result = await submit(hass, result, {CONF_HOST: HOST})
    assert result["type"] == "create_entry"


async def test_cannot_connect_then_recover(hass, player) -> None:
    await player.power_off()
    result = await submit(hass, await start(hass), {CONF_HOST: HOST})
    assert result["errors"] == {"base": "cannot_connect"}
    await player.power_on()
    result = await submit(hass, result, {CONF_HOST: HOST})
    assert result["type"] == "create_entry"


async def test_mac_asked_when_not_found(hass, player) -> None:
    with patch(f"{BASE}.config_flow.async_get_mac", AsyncMock(return_value=None)):
        result = await submit(hass, await start(hass), {CONF_HOST: HOST})
    assert result["step_id"] == "mac"
    result = await submit(hass, result, {CONF_MAC: "nonsense"})
    assert result["errors"] == {CONF_MAC: "invalid_mac"}
    result = await submit(hass, result, {CONF_MAC: "AA-BB-CC-DD-EE-FF"})
    assert result["data"] == {CONF_HOST: HOST, CONF_MAC: MAC}


async def test_already_configured(hass, setup) -> None:
    result = await submit(hass, await start(hass), {CONF_HOST: HOST})
    assert result["reason"] == "already_configured"


async def test_reconfigure_host_and_detect_mac(hass, entry, player) -> None:
    hass.config_entries.async_update_entry(
        entry, data={CONF_HOST: "192.0.2.1", CONF_MAC: NEW_MAC}, unique_id=NEW_MAC
    )
    result = await entry.start_reconfigure_flow(hass)
    result = await submit(hass, result, {CONF_HOST: HOST})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: HOST, CONF_MAC: MAC}
    assert entry.unique_id == MAC


async def test_reconfigure_bad_host(hass, setup, player) -> None:
    with patch(f"{BASE}.config_flow._async_can_connect", AsyncMock(return_value=False)):
        result = await setup.start_reconfigure_flow(hass)
        result = await submit(hass, result, {CONF_HOST: "192.0.2.1", CONF_MAC: MAC})
    assert result["errors"] == {"base": "cannot_connect"}
    assert setup.data[CONF_HOST] == HOST


async def test_reconfigure_mac_while_off(hass, setup, player) -> None:
    await player.power_off()
    result = await setup.start_reconfigure_flow(hass)
    result = await submit(hass, result, {CONF_HOST: HOST, CONF_MAC: "bad"})
    assert result["errors"] == {CONF_MAC: "invalid_mac"}
    result = await submit(hass, result, {CONF_HOST: HOST, CONF_MAC: NEW_MAC})
    assert result["reason"] == "reconfigure_successful"
    assert setup.data[CONF_MAC] == NEW_MAC
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), setup.entry_id)
    assert device.connections == {("mac", NEW_MAC)}


async def test_reconfigure_mac_not_found(hass, setup) -> None:
    result = await setup.start_reconfigure_flow(hass)
    with patch(f"{BASE}.config_flow.async_get_mac", AsyncMock(return_value=None)):
        result = await submit(hass, result, {CONF_HOST: HOST})
    assert result["errors"] == {CONF_MAC: "mac_not_found"}


async def test_reconfigure_to_other_player(hass, setup) -> None:
    MockConfigEntry(
        domain=DOMAIN, unique_id=NEW_MAC, data={CONF_HOST: "x", CONF_MAC: NEW_MAC}
    ).add_to_hass(hass)
    result = await setup.start_reconfigure_flow(hass)
    result = await submit(hass, result, {CONF_HOST: HOST, CONF_MAC: NEW_MAC})
    assert result["reason"] == "already_configured"
    assert setup.data[CONF_MAC] == MAC


async def discover(hass, ip, mac):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(ip=ip, hostname="", macaddress=mac.replace(":", "")),
    )
    await hass.async_block_till_done()
    return result


async def test_dhcp_updates_known_player(hass, entry) -> None:
    result = await discover(hass, "192.0.2.9", MAC)
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == "192.0.2.9"


async def test_dhcp_same_host_other_mac(hass, entry) -> None:
    result = await discover(hass, HOST, NEW_MAC)
    assert result["reason"] == "already_configured"
    assert entry.data == {CONF_HOST: HOST, CONF_MAC: MAC}


async def test_dhcp_offers_new_player(hass, player) -> None:
    await player.power_off()
    result = await discover(hass, HOST, MAC)
    assert result["step_id"] == "confirm"
    result = await submit(hass, result, {})
    assert result["errors"] == {"base": "cannot_connect"}
    await player.power_on()
    result = await submit(hass, result, {})
    assert result["type"] == "create_entry"
    assert result["data"] == {CONF_HOST: HOST, CONF_MAC: MAC}


async def test_manual_setup_while_discovered(hass, player) -> None:
    await discover(hass, HOST, MAC)
    result = await submit(hass, await start(hass), {CONF_HOST: HOST})
    assert result["type"] == "create_entry"
    assert not hass.config_entries.flow.async_progress()


@pytest.mark.parametrize(
    "value", [None, "", "00:00:00:00:00:00", "<incomplete>", "gg:bb:cc:dd:ee:ff"]
)
def test_unusable_macs(value) -> None:
    assert normalize_mac(value) is None
