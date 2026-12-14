"""Strompreis und mittlere Druckleistung aus Home Assistant an den Katalog senden.

Läuft neben den Sensoren: Fehler werden nur protokolliert und stören die Abfrage nie.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import DruckKatalogClient
from .const import (
    CONF_BASE_LOAD_W,
    CONF_PASSWORD,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_STATUS_ENTITIES,
    CONF_THRESHOLD_W,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_THRESHOLD_W,
    DOMAIN,
    HISTORY_DAYS,
    RECALC_INTERVAL,
)
from .power_calc import (
    MAX_WATTS,
    MIN_WATTS,
    mean_watts,
    number,
    power_factor,
    price_in_eur_per_kwh,
)
from .power_sync import OnceLog, PowerSync

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
MAX_NAME = 100  # so lang darf der Name im Katalog sein


def _store(hass: HomeAssistant, entry: ConfigEntry) -> Store:
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.power")


def _sync(store: Store, client: DruckKatalogClient, log: OnceLog) -> PowerSync:
    async def load() -> set[str]:
        return set((await store.async_load() or {}).get("linked", []))

    async def save(linked: set[str]) -> None:
        await store.async_save({"linked": sorted(linked)})

    return PowerSync(client.async_send_power, load, save, log)


async def async_release(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Beim Entfernen des Eintrags die Verbindung im Katalog lösen (so gut es geht)."""
    store = _store(hass, entry)
    client = DruckKatalogClient(
        async_get_clientsession(hass),
        entry.data[CONF_URL],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    try:
        await _sync(store, client, OnceLog()).async_send({}, set())
        await store.async_remove()
    except Exception:  # noqa: BLE001 - das Entfernen darf daran nicht scheitern
        _LOGGER.exception("Verbindung der Stromwerte konnte nicht gelöst werden")


class PowerPush:
    """Sendet Preisänderungen zeitnah und rechnet die Watt stündlich neu."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: DruckKatalogClient) -> None:
        self.hass = hass
        self.entry = entry
        options = entry.options
        self._price_entity: str | None = options.get(CONF_PRICE_ENTITY) or None
        self._power_entity: str | None = options.get(CONF_POWER_ENTITY) or None
        self._status_entities: list[str] = list(options.get(CONF_STATUS_ENTITIES) or [])
        threshold = options.get(CONF_THRESHOLD_W)
        self._threshold = float(DEFAULT_THRESHOLD_W if threshold is None else threshold)
        self._base_load = float(options.get(CONF_BASE_LOAD_W) or 0)  # 0 = kein Abzug
        self._log = OnceLog()
        self._sync = _sync(_store(hass, entry), client, self._log)
        self._lock = asyncio.Lock()
        self._watts: dict[str, Any] | None = None  # Ergebnis der letzten Berechnung

    @callback
    def async_start(self) -> None:
        # erst wenn Home Assistant ganz gestartet ist, sind die gewählten Entitäten da
        self.entry.async_on_unload(async_at_started(self.hass, self._async_started))

    @callback
    def _async_started(self, hass: HomeAssistant) -> None:
        self._run(self._async_refresh())
        if self._price_entity:
            self.entry.async_on_unload(
                async_track_state_change_event(hass, [self._price_entity], self._async_price_changed)
            )
        # auch ohne Auswahl: ein fehlgeschlagenes Abmelden wird so nachgeholt
        self.entry.async_on_unload(async_track_time_interval(hass, self._async_tick, RECALC_INTERVAL))

    def _run(self, job) -> None:
        self.entry.async_create_background_task(self.hass, job, f"{DOMAIN}_power")

    @callback
    def _async_tick(self, _now: datetime) -> None:
        self._run(self._async_refresh())

    @callback
    def _async_price_changed(self, event: Event) -> None:
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if old is not None and new is not None and (old.state, old.attributes.get("unit_of_measurement")) == (
            new.state,
            new.attributes.get("unit_of_measurement"),
        ):
            return
        self._run(self._async_send_price())

    async def _async_refresh(self) -> None:
        """Watt neu berechnen und zusammen mit dem Preis senden."""
        async with self._lock:
            try:
                self._watts = await self._async_compute_watts()
            except Exception:  # noqa: BLE001 - z. B. Fehler im Recorder
                self._watts = None
                self._log.warn("history", "Verlauf für die Druckleistung konnte nicht gelesen werden")
                _LOGGER.debug("Verlauf nicht lesbar", exc_info=True)
            await self._async_send()

    async def _async_send_price(self) -> None:
        # wartet auf eine laufende Berechnung, damit Preis und Watt nicht einzeln ankommen
        async with self._lock:
            await self._async_send()

    async def _async_send(self) -> None:
        try:
            values: dict[str, dict[str, Any]] = {}
            configured: set[str] = set()
            if self._price_entity:
                configured.add("price")
                if price := self._read_price():
                    values["price"] = price
            if self._power_entity:
                configured.add("watts")
                if self._watts:
                    values["watts"] = self._watts
            await self._sync.async_send(values, configured)
        except Exception:  # noqa: BLE001 - darf die Sensoren nicht stören
            _LOGGER.exception("Stromwerte konnten nicht gesendet werden")

    def _read_price(self) -> dict[str, Any] | None:
        state = self.hass.states.get(self._price_entity)
        price, problem = price_in_eur_per_kwh(
            state.state if state else "unavailable",
            state.attributes.get("unit_of_measurement") if state else None,
        )
        if price is None:
            self._log.warn("price", "Strompreis aus %s nicht gesendet: %s", self._price_entity, problem)
            return None
        self._log.clear("price")
        return {"value": price, "entity": self._price_entity, "name": state.name}

    async def _async_compute_watts(self) -> dict[str, Any] | None:
        if not self._power_entity:
            return None
        if "recorder" not in self.hass.config.components:
            self._log.warn("recorder", "Keine Watt gesendet: die Verlaufsaufzeichnung (recorder) ist nicht aktiv")
            return None
        state = self.hass.states.get(self._power_entity)
        factor = power_factor(state.attributes.get("unit_of_measurement") if state else None)
        if factor is None:
            self._log.warn("unit", "Keine Watt gesendet: %s ist nicht da oder hat nicht die Einheit W oder kW", self._power_entity)
            return None
        self._log.clear("unit")

        from homeassistant.components.recorder import get_instance

        end = dt_util.utcnow()
        watts = await get_instance(self.hass).async_add_executor_job(
            self._mean_from_history, end - timedelta(days=HISTORY_DAYS), end, factor
        )
        self._log.clear("history")
        if watts is None:
            hint = ""
            if self._base_load and not self._status_entities:
                hint = f" (nach Abzug von {self._base_load:g} W über der Schwelle von {self._threshold:g} W)"
            self._log.warn(
                "data", "Noch keine Watt gesendet: zu wenig Druckzeit im Verlauf von %s%s", self._power_entity, hint
            )
            return None
        if self._base_load and watts < MIN_WATTS:
            self._log.warn(
                "data",
                "Keine Watt gesendet: nach Abzug der Grundlast von %g W bleiben von %s weniger als %g W - "
                "Abzug in den Optionen prüfen",
                self._base_load,
                self._power_entity,
                MIN_WATTS,
            )
            return None
        if not MIN_WATTS <= watts <= MAX_WATTS:
            self._log.warn("data", "Keine Watt gesendet: Mittelwert %.1f W liegt außerhalb der Grenzen", watts)
            return None
        self._log.clear("data")
        name = state.name
        if self._base_load:
            # damit man im Katalog sieht, dass abgezogen wurde
            amount = f"{self._base_load:g}".replace(".", ",")
            suffix = f" (abzgl. {amount} W Grundlast)"
            name = name[: MAX_NAME - len(suffix)] + suffix
        return {"value": round(watts, 1), "entity": self._power_entity, "name": name}

    def _mean_from_history(self, start: datetime, end: datetime, factor: float) -> float | None:
        """Läuft im Executor des Recorders."""
        from homeassistant.components.recorder import history

        states = history.get_significant_states(
            self.hass,
            start,
            end,
            [self._power_entity, *self._status_entities],
            include_start_time_state=True,
            significant_changes_only=True,
            no_attributes=True,
        )
        power = []
        for item in states.get(self._power_entity, []):
            value = number(item.state)
            power.append((item.last_updated.timestamp(), None if value is None else value * factor))
        statuses = None
        if self._status_entities:
            statuses = [
                [(item.last_updated.timestamp(), item.state) for item in states.get(entity, [])]
                for entity in self._status_entities
            ]
        return mean_watts(
            power, statuses, start.timestamp(), end.timestamp(), self._threshold, self._base_load
        )
