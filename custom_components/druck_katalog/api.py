"""Client für die Web-API des Druck-Katalogs (Anmeldung per Sitzungs-Cookie)."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import CSRF_HEADER, SESSION_COOKIE

TIMEOUT = aiohttp.ClientTimeout(total=20)


class DruckKatalogError(Exception):
    """Basisfehler."""


class CannotConnect(DruckKatalogError):
    """Server nicht erreichbar oder Fehlerantwort."""


class InvalidAuth(DruckKatalogError):
    """Benutzername oder Passwort falsch."""


class LockedOut(DruckKatalogError):
    """Zu viele Fehlversuche, der Katalog sperrt die Anmeldung vorübergehend."""


class PasswordChangeRequired(DruckKatalogError):
    """Der Benutzer muss sein Passwort erst im Katalog ändern."""


class NotSupported(DruckKatalogError):
    """Der Katalog kennt die Route nicht (älter als 1.3)."""


class Rejected(DruckKatalogError):
    """Der Katalog hat die gesendeten Werte abgelehnt."""


class DruckKatalogClient:
    """Meldet sich an, liest die Daten des angemeldeten Benutzers und meldet Stromwerte."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        username: str,
        password: str,
    ) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._username = username
        self._password = password
        self._token: str | None = None

    async def async_login(self) -> dict[str, Any]:
        """Anmelden, Sitzungs-Cookie merken, Benutzerdaten zurückgeben."""
        try:
            async with self._session.post(
                f"{self._url}/api/login",
                json={"username": self._username, "password": self._password},
                headers=CSRF_HEADER,
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 401:
                    raise InvalidAuth
                if resp.status == 429:
                    raise LockedOut
                if resp.status >= 400:
                    raise CannotConnect(f"Login: HTTP {resp.status}")
                data = await resp.json(content_type=None)
                morsel = resp.cookies.get(SESSION_COOKIE)
                if morsel is None or not morsel.value:
                    raise CannotConnect("Login lieferte kein Sitzungs-Cookie")
                self._token = morsel.value
                return data.get("user", {}) if isinstance(data, dict) else {}
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CannotConnect(str(err)) from err

    async def async_get(self, path: str, _retry: bool = True) -> Any:
        """GET auf einen /api-Pfad; bei abgelaufener Sitzung einmal neu anmelden."""
        if self._token is None:
            await self.async_login()
        try:
            async with self._session.get(
                f"{self._url}{path}",
                headers={**CSRF_HEADER, "Cookie": f"{SESSION_COOKIE}={self._token}"},
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 401 and _retry:
                    self._token = None
                    return await self.async_get(path, _retry=False)
                if resp.status == 401:
                    raise InvalidAuth
                if resp.status == 403:
                    raise PasswordChangeRequired
                if resp.status >= 400:
                    raise CannotConnect(f"{path}: HTTP {resp.status}")
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CannotConnect(str(err)) from err

    async def async_send_power(self, payload: dict[str, Any], _retry: bool = True) -> Any:
        """Strompreis/Watt an den Katalog senden (PUT /api/ha/power)."""
        if self._token is None:
            await self.async_login()
        try:
            async with self._session.put(
                f"{self._url}/api/ha/power",
                json=payload,
                headers={**CSRF_HEADER, "Cookie": f"{SESSION_COOKIE}={self._token}"},
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 401 and _retry:
                    self._token = None
                    return await self.async_send_power(payload, _retry=False)
                if resp.status == 401:
                    raise InvalidAuth
                if resp.status == 403:
                    raise PasswordChangeRequired
                if resp.status == 404:
                    raise NotSupported
                if resp.status == 400:
                    data = await resp.json(content_type=None)
                    raise Rejected(data.get("error", "") if isinstance(data, dict) else "")
                if resp.status >= 400:
                    raise CannotConnect(f"/api/ha/power: HTTP {resp.status}")
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise CannotConnect(str(err)) from err

    async def async_fetch_all(self) -> dict[str, Any]:
        """Alle für die Entitäten nötigen Listen holen."""
        filaments, printers, prints, lookups = await asyncio.gather(
            self.async_get("/api/filaments"),
            self.async_get("/api/printers"),
            self.async_get("/api/prints"),
            self.async_get("/api/lookups"),
        )
        return {
            "filaments": filaments if isinstance(filaments, list) else [],
            "printers": printers if isinstance(printers, list) else [],
            "prints": prints if isinstance(prints, list) else [],
            "lookups": lookups if isinstance(lookups, dict) else {},
        }
