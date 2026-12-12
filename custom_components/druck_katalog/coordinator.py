"""Daten holen und für die Sensoren aufbereiten."""

from __future__ import annotations

from datetime import date, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    CannotConnect,
    DruckKatalogClient,
    InvalidAuth,
    LockedOut,
    PasswordChangeRequired,
)
from .const import (
    CONF_LOW_STOCK_G,
    CONF_SCAN_MINUTES,
    DEFAULT_LOW_STOCK_G,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    RESULT_OK,
    STATUS_EMPTY,
)

_LOGGER = logging.getLogger(__name__)


def _num(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _normalize_filament(f: dict[str, Any]) -> dict[str, Any]:
    """Ein Filament in eine flache, sprechende Form bringen."""
    remaining = _num(f.get("remaining_g")) or 0.0
    spool_weight = _num(f.get("spool_weight_g")) or 0.0
    spools = int(_num(f.get("spool_count")) or 1)
    capacity = spool_weight * spools
    price = _num(f.get("price"))  # Preis je Spule
    # gleiche Formel wie die Filament-Übersicht im Katalog
    value = (price / spool_weight) * remaining if price and spool_weight else 0.0
    brand = str(f.get("brand") or "").strip()
    material = str(f.get("material") or "").strip()
    color = str(f.get("color_name") or "").strip()
    return {
        "id": f.get("id"),
        "name": " ".join(p for p in (brand, material, color) if p),
        "brand": brand,
        "material": material,
        "product": f.get("product") or "",
        "color": color,
        "color_hex": f.get("color_hex") or "",
        "remaining_g": round(remaining, 1),
        "spool_weight_g": spool_weight,
        "spools": spools,
        "percent": round(remaining / capacity * 100) if capacity else None,
        "price_per_spool": price,
        "value": round(value, 2),
        "value_raw": value,  # ungerundet, damit Summen nicht um Cent abweichen
        "tracked": f.get("remaining_g") is not None,  # ohne Angabe ist der Restbestand unbekannt, nicht 0
        "status": f.get("status") or "",
        "location": f.get("location") or "",
        "shop": f.get("shop") or "",
        "with_spool": bool(f.get("with_spool")),
        # leer = Status „leer“ oder 0 g Restbestand (Status wird im Katalog nicht immer nachgezogen)
        "active": (f.get("status") or "") != STATUS_EMPTY and f.get("remaining_g") != 0,
    }


def _group(items: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for f in items:
        name = f[key] or "Unbekannt"
        g = out.setdefault(name, {"entries": 0, "spools": 0, "grams": 0.0, "value": 0.0, "filaments": []})
        g["entries"] += 1
        g["spools"] += f["spools"]
        g["grams"] = round(g["grams"] + f["remaining_g"], 1)
        g["value"] = g["value"] + f["value_raw"]
        g["filaments"].append(f"{f['name']} ({f['remaining_g']:.0f} g)")
    for g in out.values():
        g["value"] = round(g["value"], 2)
    return out


def build_data(raw: dict[str, Any], low_stock_g: float) -> dict[str, Any]:
    """Rohdaten der API zu den Werten für die Sensoren verdichten."""
    all_fil = [_normalize_filament(f) for f in raw["filaments"]]
    active = [f for f in all_fil if f["active"]]
    low = sorted(
        (f for f in active if f["tracked"] and f["remaining_g"] < low_stock_g),
        key=lambda f: f["remaining_g"],
    )
    priced = [f for f in active if f["value_raw"] > 0]
    priced_g = sum(f["remaining_g"] for f in priced)
    lowest = min((f for f in active if f["tracked"]), key=lambda f: f["remaining_g"], default=None)

    prints = raw["prints"]
    today = date.today()
    dated = [(d, p) for p in prints if (d := _parse_date(p.get("date")))]
    last = max(dated, key=lambda x: (x[0], x[1].get("id") or 0), default=None)
    ok_count = sum(1 for p in prints if p.get("result") == RESULT_OK)
    stats = raw["lookups"].get("stats", {})

    return {
        "filaments": all_fil,
        "active": active,
        "low": low,
        "empty_count": len(all_fil) - len(active),
        "stock_g": round(sum(f["remaining_g"] for f in active), 1),
        "stock_value": round(sum(f["value_raw"] for f in active), 2),
        "spools": sum(f["spools"] for f in active),
        "avg_price_kg": round(sum(f["value_raw"] for f in priced) / priced_g * 1000, 2) if priced_g else None,
        "lowest": lowest,
        "brands": _group(active, "brand"),
        "materials": _group(active, "material"),
        "printers": [
            {
                "name": p.get("name"),
                "model": p.get("model") or "",
                "status": p.get("status") or "",
                "prints": (p.get("usage") or {}).get("n", 0),
                "hours": round(((p.get("usage") or {}).get("minutes", 0) or 0) / 60, 1),
            }
            for p in raw["printers"]
        ],
        "models_count": stats.get("models"),
        "prints_count": len(prints),
        "prints_grams": round(sum(_num(p.get("grams")) or 0 for p in prints), 1),
        "prints_hours": round(sum(_num(p.get("duration_min")) or 0 for p in prints) / 60, 1),
        "prints_ok_percent": round(ok_count / len(prints) * 100) if prints else None,
        "prints_30d": sum(1 for d, _ in dated if (today - d).days <= 30),
        "last_print": (
            {
                "date": last[0],
                "title": last[1].get("title") or last[1].get("model_title") or "",
                "printer": last[1].get("printer_name") or "",
                "grams": last[1].get("grams"),
                "result": last[1].get("result") or "",
            }
            if last
            else None
        ),
    }


class DruckKatalogCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fragt den Katalog regelmäßig ab."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: DruckKatalogClient,
        user: dict[str, Any],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=entry.options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES)
            ),
        )
        self.client = client
        self.user = user

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            raw = await self.client.async_fetch_all()
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed("Anmeldung im Druck-Katalog fehlgeschlagen") from err
        except PasswordChangeRequired as err:
            raise ConfigEntryAuthFailed(
                "Das Passwort muss zuerst im Druck-Katalog geändert werden"
            ) from err
        except LockedOut as err:
            raise UpdateFailed("Anmeldung im Katalog vorübergehend gesperrt") from err
        except CannotConnect as err:
            raise UpdateFailed(str(err)) from err
        low = self.config_entry.options.get(CONF_LOW_STOCK_G, DEFAULT_LOW_STOCK_G)
        return build_data(raw, float(low))
