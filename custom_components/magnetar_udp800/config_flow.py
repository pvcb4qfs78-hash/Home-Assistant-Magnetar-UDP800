"""Config flow for the Magnetar UDP800."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .client import MagnetarClient, MagnetarConnectionError
from .const import DOMAIN
from .discovery import async_discover, async_get_mac, normalize_mac

TITLE = "Magnetar UDP800"


async def _async_can_connect(host: str) -> bool:
    try:
        await MagnetarClient(host).async_check_connection()
    except MagnetarConnectionError:
        return False
    return True


class MagnetarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a player."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._host = ""
        self._mac = ""
        self._found: list[str] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Search the network, then offer what was found or ask for the address."""
        configured = {entry.data[CONF_HOST] for entry in self._async_current_entries()}
        self._found = [
            host for host in await async_discover(self.hass) if host not in configured
        ]
        if self._found:
            return await self.async_step_discovered()
        return await self.async_step_manual()

    async def async_step_discovered(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a discovered player or type another address."""
        return await self._async_host_step("discovered", user_input)

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address."""
        return await self._async_host_step("manual", user_input)

    async def _async_host_step(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._host = user_input[CONF_HOST].strip()
            if self._host and await _async_can_connect(self._host):
                mac = await async_get_mac(self.hass, self._host)
                if mac is None:
                    return await self.async_step_mac()
                return await self._async_create(mac)
            errors["base"] = "cannot_connect"

        if step_id == "discovered":
            field: Any = SelectSelector(
                SelectSelectorConfig(options=self._found, custom_value=True)
            )
            default = self._host or self._found[0]
        else:
            field = str
            default = self._host
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=default)
                    if default
                    else vol.Required(CONF_HOST): field
                }
            ),
            errors=errors,
        )

    async def async_step_mac(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the MAC address when it could not be looked up."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if mac := normalize_mac(user_input[CONF_MAC]):
                return await self._async_create(mac)
            errors[CONF_MAC] = "invalid_mac"
        return self.async_show_form(
            step_id="mac",
            data_schema=vol.Schema({vol.Required(CONF_MAC): str}),
            errors=errors,
            description_placeholders={"host": self._host},
        )

    async def _async_create(self, mac: str) -> ConfigFlowResult:
        # The same player may also be waiting as a discovery.
        await self.async_set_unique_id(mac, raise_on_progress=False)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        return self.async_create_entry(
            title=TITLE, data={CONF_HOST: self._host, CONF_MAC: mac}
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the IP or MAC address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            typed_mac = user_input.get(CONF_MAC, "").strip()
            mac = normalize_mac(typed_mac)
            if typed_mac and mac is None:
                errors[CONF_MAC] = "invalid_mac"
            # Correcting only the MAC address has to work while the player is off.
            elif (host != entry.data[CONF_HOST] or mac is None) and not (
                host and await _async_can_connect(host)
            ):
                errors["base"] = "cannot_connect"
            elif mac is None and (mac := await async_get_mac(self.hass, host)) is None:
                errors[CONF_MAC] = "mac_not_found"
            if not errors and mac is not None:
                other = await self.async_set_unique_id(mac, raise_on_progress=False)
                if other is not None and other.entry_id != entry.entry_id:
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=mac,
                    data_updates={CONF_HOST: host, CONF_MAC: mac},
                )

        suggested = user_input or entry.data
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): str, vol.Optional(CONF_MAC): str}),
                suggested,
            ),
            errors=errors,
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Offer a new player, or follow a known one to a new IP address."""
        self._host = discovery_info.ip
        self._mac = format_mac(discovery_info.macaddress)
        await self.async_set_unique_id(self._mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        # Set up with a MAC address that differs from the real one.
        self._async_abort_entries_match({CONF_HOST: self._host})
        self.context["title_placeholders"] = {"name": self._host}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a player that Home Assistant discovered."""
        errors: dict[str, str] = {}
        if user_input is not None:
            # Checked here because a player joins the network before it is ready.
            if await _async_can_connect(self._host):
                return await self._async_create(self._mac)
            errors["base"] = "cannot_connect"
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            errors=errors,
            description_placeholders={"host": self._host},
        )
