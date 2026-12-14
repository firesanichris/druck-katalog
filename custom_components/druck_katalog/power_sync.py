"""Entscheidet, was an den Katalog geht, und merkt sich, welche Werte er aus Home Assistant hat."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
from typing import Any

from .api import DruckKatalogError, InvalidAuth, NotSupported, PasswordChangeRequired, Rejected

_LOGGER = logging.getLogger(__name__)


class OnceLog:
    """Jede Störung nur einmal melden, bis sie wieder behoben ist."""

    def __init__(self) -> None:
        self._active: set[str] = set()

    def warn(self, key: str, message: str, *args: Any) -> None:
        if key not in self._active:
            self._active.add(key)
            _LOGGER.warning(message, *args)

    def clear(self, key: str) -> None:
        self._active.discard(key)


class PowerSync:
    """Felder „price“ und „watts“: senden, was es gibt, und Abgewähltes einmal abmelden."""

    def __init__(
        self,
        send: Callable[[dict[str, Any]], Awaitable[Any]],
        load: Callable[[], Awaitable[set[str]]],
        save: Callable[[set[str]], Awaitable[None]],
        log: OnceLog,
    ) -> None:
        self._send = send
        self._load = load
        self._save = save
        self._log = log
        self._auth_failed = False

    async def async_send(self, values: dict[str, dict[str, Any]], configured: set[str]) -> bool:
        """values: aktuell ermittelte Werte; configured: in den Optionen gewählte Felder.

        Ein gewähltes Feld ohne Wert wird weggelassen (im Katalog unverändert), ein früher
        gesendetes, jetzt abgewähltes Feld geht als null (nicht mehr aus Home Assistant).
        Gibt False zurück, wenn das Senden fehlgeschlagen ist.
        """
        # nach einer abgelehnten Anmeldung nicht weiter probieren (Login-Sperre); nach dem
        # Neu-Anmelden lädt Home Assistant den Eintrag neu und damit auch dieses Objekt
        if self._auth_failed:
            return False
        linked = await self._load()
        released = linked - configured
        payload: dict[str, Any] = {**values, **{field: None for field in released}}
        if not payload:
            return True
        # vor dem Senden merken: geht nur die Antwort verloren, wird beim Abwählen trotzdem abgemeldet
        if set(values) - linked:
            await self._save(linked | set(values))
        try:
            await self._send(payload)
        except NotSupported:
            self._log.warn("send", "Strompreis und Watt nicht gesendet: Druck-Katalog ab 1.3 nötig")
            await self._save(linked - released)  # ein alter Katalog hat keine Verbindungen
            return False
        except Rejected as err:
            self._log.warn("send", "Der Druck-Katalog hat die Stromwerte abgelehnt: %s", err)
            await self._save(linked)
            return False
        except (InvalidAuth, PasswordChangeRequired):
            self._auth_failed = True
            self._log.warn("send", "Stromwerte nicht gesendet: Anmeldung im Druck-Katalog abgelehnt")
            return False
        except DruckKatalogError as err:
            self._log.warn("send", "Stromwerte konnten nicht an den Druck-Katalog gesendet werden: %s", type(err).__name__)
            return False
        self._log.clear("send")
        await self._save((linked | set(values)) - released)
        return True
