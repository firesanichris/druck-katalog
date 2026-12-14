"""Druck-Katalog: Filamentbestand, Lagerwert und Druckprotokoll in Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    CannotConnect,
    DruckKatalogClient,
    InvalidAuth,
    LockedOut,
    PasswordChangeRequired,
)
from .const import CONF_PASSWORD, CONF_URL, CONF_USERNAME
from .coordinator import DruckKatalogCoordinator
from .power_push import PowerPush, async_release

PLATFORMS = [Platform.SENSOR]

type DruckKatalogConfigEntry = ConfigEntry[DruckKatalogCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: DruckKatalogConfigEntry) -> bool:
    client = DruckKatalogClient(
        async_get_clientsession(hass),
        entry.data[CONF_URL],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    try:
        user = await client.async_login()
    except (InvalidAuth, PasswordChangeRequired) as err:
        raise ConfigEntryAuthFailed from err
    except (CannotConnect, LockedOut) as err:
        raise ConfigEntryNotReady(str(err) or "Katalog nicht erreichbar") from err

    coordinator = DruckKatalogCoordinator(hass, entry, client, user)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    PowerPush(hass, entry, client).async_start()
    return True


async def _async_options_updated(hass: HomeAssistant, entry: DruckKatalogConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: DruckKatalogConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: DruckKatalogConfigEntry) -> None:
    await async_release(hass, entry)
