"""Einrichtung: Adresse und Anmeldung des Katalog-Benutzers abfragen."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .api import (
    CannotConnect,
    DruckKatalogClient,
    InvalidAuth,
    LockedOut,
    PasswordChangeRequired,
)
from .const import (
    CONF_BASE_LOAD_W,
    CONF_LOW_STOCK_G,
    CONF_PASSWORD,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_SCAN_MINUTES,
    CONF_STATUS_ENTITIES,
    CONF_THRESHOLD_W,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_LOW_STOCK_G,
    DEFAULT_SCAN_MINUTES,
    DEFAULT_THRESHOLD_W,
    DEFAULT_URL,
    DOMAIN,
)


def _normalize_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if "://" not in url:
        url = f"https://{url}"
    return url


class DruckKatalogConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtungsdialog."""

    VERSION = 1

    async def _try_login(self, url: str, username: str, password: str) -> tuple[dict | None, str | None]:
        client = DruckKatalogClient(async_get_clientsession(self.hass), url, username, password)
        try:
            user = await client.async_login()
            await client.async_get("/api/lookups")  # prüft auch „Passwort ändern“-Sperre
        except InvalidAuth:
            return None, "invalid_auth"
        except LockedOut:
            return None, "locked_out"
        except PasswordChangeRequired:
            return None, "password_change_required"
        except CannotConnect:
            return None, "cannot_connect"
        return user, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _normalize_url(user_input[CONF_URL])
            username = user_input[CONF_USERNAME].strip()
            if not urlparse(url).hostname:
                errors[CONF_URL] = "invalid_url"
            else:
                user, error = await self._try_login(url, username, user_input[CONF_PASSWORD])
                if error:
                    errors["base"] = error
                else:
                    await self.async_set_unique_id(f"{urlparse(url).netloc}_{username.lower()}")
                    self._abort_if_unique_id_configured()
                    title = (user or {}).get("display_name") or username
                    return self.async_create_entry(
                        title=f"Druck-Katalog ({title})",
                        data={
                            CONF_URL: url,
                            CONF_USERNAME: username,
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL, default=(user_input or {}).get(CONF_URL, DEFAULT_URL)): str,
                    vol.Required(CONF_USERNAME, default=(user_input or {}).get(CONF_USERNAME, "")): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            _, error = await self._try_login(
                entry.data[CONF_URL], entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={"username": entry.data[CONF_USERNAME]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DruckKatalogOptionsFlow()


class DruckKatalogOptionsFlow(OptionsFlow):
    """„Fast leer“, Abfrageintervall und die Entitäten für die Stromwerte."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options

        # suggested_value statt default, damit man ein Feld auch wieder leeren kann
        def optional(key: str, fallback: Any = None) -> vol.Optional:
            return vol.Optional(key, description={"suggested_value": opts.get(key, fallback)})

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LOW_STOCK_G, default=opts.get(CONF_LOW_STOCK_G, DEFAULT_LOW_STOCK_G)
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=1000)),
                    vol.Required(
                        CONF_SCAN_MINUTES, default=opts.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES)
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=60)),
                    optional(CONF_PRICE_ENTITY): EntitySelector(
                        EntitySelectorConfig(domain=["sensor", "input_number", "number"])
                    ),
                    optional(CONF_POWER_ENTITY): EntitySelector(
                        EntitySelectorConfig(domain="sensor", device_class="power")
                    ),
                    optional(CONF_BASE_LOAD_W): NumberSelector(
                        NumberSelectorConfig(
                            min=0, max=5000, step=0.1, mode=NumberSelectorMode.BOX, unit_of_measurement="W"
                        )
                    ),
                    optional(CONF_STATUS_ENTITIES): EntitySelector(
                        EntitySelectorConfig(domain=["sensor", "binary_sensor"], multiple=True)
                    ),
                    optional(CONF_THRESHOLD_W, DEFAULT_THRESHOLD_W): NumberSelector(
                        NumberSelectorConfig(
                            min=0, max=5000, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="W"
                        )
                    ),
                }
            ),
        )
