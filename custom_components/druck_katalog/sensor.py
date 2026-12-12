"""Sensoren des Druck-Katalogs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from . import DruckKatalogConfigEntry
from .const import CONF_URL, CONF_USERNAME, DOMAIN
from .coordinator import DruckKatalogCoordinator

PARALLEL_UPDATES = 0

# Große Listen gehören nicht in die Langzeit-Statistik/den Verlauf
_BIG_ATTRS = frozenset({"filaments", "brands", "materials", "printers", "low_filaments"})


def _fil_brief(f: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": f["name"],
        "brand": f["brand"],
        "material": f["material"],
        "color": f["color"],
        "color_hex": f["color_hex"],
        "remaining_g": f["remaining_g"],
        "percent": f["percent"],
        "spools": f["spools"],
        "value": f["value"],
        "location": f["location"],
        "status": f["status"],
    }


@dataclass(frozen=True, kw_only=True)
class DKDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSORS: tuple[DKDescription, ...] = (
    # ---- Filamente
    DKDescription(
        key="filaments",
        translation_key="filaments",
        icon="mdi:printer-3d-nozzle-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d["active"]),
        attrs_fn=lambda d: {"filaments": [_fil_brief(f) for f in d["active"]]},
    ),
    DKDescription(
        key="spools",
        translation_key="spools",
        icon="mdi:database",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d["spools"],
    ),
    DKDescription(
        key="stock",
        translation_key="stock",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda d: d["stock_g"],
    ),
    DKDescription(
        key="stock_value",
        translation_key="stock_value",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        suggested_display_precision=2,
        value_fn=lambda d: d["stock_value"],
    ),
    DKDescription(
        key="avg_price_kg",
        translation_key="avg_price_kg",
        icon="mdi:cash",
        native_unit_of_measurement="EUR/kg",
        suggested_display_precision=2,
        value_fn=lambda d: d["avg_price_kg"],
    ),
    DKDescription(
        key="low_stock",
        translation_key="low_stock",
        icon="mdi:alert-circle-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d["low"]),
        attrs_fn=lambda d: {"low_filaments": [_fil_brief(f) for f in d["low"]]},
    ),
    DKDescription(
        key="empty",
        translation_key="empty",
        icon="mdi:tray-remove",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d["empty_count"],
    ),
    DKDescription(
        key="lowest",
        translation_key="lowest",
        icon="mdi:arrow-collapse-down",
        value_fn=lambda d: d["lowest"]["name"] if d["lowest"] else None,
        attrs_fn=lambda d: (
            {"remaining_g": d["lowest"]["remaining_g"], "percent": d["lowest"]["percent"]}
            if d["lowest"]
            else {}
        ),
    ),
    DKDescription(
        key="brands",
        translation_key="brands",
        icon="mdi:factory",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d["brands"]),
        attrs_fn=lambda d: {"brands": d["brands"]},
    ),
    DKDescription(
        key="materials",
        translation_key="materials",
        icon="mdi:shape-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d["materials"]),
        attrs_fn=lambda d: {"materials": d["materials"]},
    ),
    # ---- Drucke / Drucker / Dateien
    DKDescription(
        key="prints",
        translation_key="prints",
        icon="mdi:printer-3d",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: d["prints_count"],
    ),
    DKDescription(
        key="prints_30d",
        translation_key="prints_30d",
        icon="mdi:calendar-month",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d["prints_30d"],
    ),
    DKDescription(
        key="print_hours",
        translation_key="print_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=1,
        value_fn=lambda d: d["prints_hours"],
    ),
    DKDescription(
        key="print_grams",
        translation_key="print_grams",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value_fn=lambda d: d["prints_grams"],
    ),
    DKDescription(
        key="success_rate",
        translation_key="success_rate",
        icon="mdi:check-decagram-outline",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d["prints_ok_percent"],
    ),
    DKDescription(
        key="last_print",
        translation_key="last_print",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d: d["last_print"]["date"] if d["last_print"] else None,
        attrs_fn=lambda d: (
            {k: v for k, v in d["last_print"].items() if k != "date"} if d["last_print"] else {}
        ),
    ),
    DKDescription(
        key="printers",
        translation_key="printers",
        icon="mdi:printer-3d-nozzle",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d["printers"]),
        attrs_fn=lambda d: {"printers": d["printers"]},
    ),
    DKDescription(
        key="models",
        translation_key="models",
        icon="mdi:file-cad",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d["models_count"],
    ),
)


def _device(entry: DruckKatalogConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"Druck-Katalog {entry.data[CONF_USERNAME]}",
        manufacturer="Druck-Katalog",
        model="Web-App",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=entry.data[CONF_URL],
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DruckKatalogConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(DKSensor(coordinator, entry, desc) for desc in SENSORS)

    # Je Hersteller und je Material ein eigener Bestands-Sensor; neue entstehen automatisch
    known: set[tuple[str, str]] = set()

    @callback
    def _add_groups() -> None:
        new = []
        for kind, data_key in (("brand", "brands"), ("material", "materials")):
            for name in coordinator.data[data_key]:
                if (kind, name) not in known:
                    known.add((kind, name))
                    new.append(DKGroupSensor(coordinator, entry, kind, data_key, name))
        if new:
            async_add_entities(new)

    _add_groups()
    entry.async_on_unload(coordinator.async_add_listener(_add_groups))


class DKBase(CoordinatorEntity[DruckKatalogCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = _BIG_ATTRS

    def __init__(self, coordinator: DruckKatalogCoordinator, entry: DruckKatalogConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = _device(entry)


class DKSensor(DKBase):
    entity_description: DKDescription

    def __init__(
        self,
        coordinator: DruckKatalogCoordinator,
        entry: DruckKatalogConfigEntry,
        description: DKDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator.data) if fn else None


class DKGroupSensor(DKBase):
    """Restbestand eines Herstellers bzw. Materials in Gramm."""

    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(
        self,
        coordinator: DruckKatalogCoordinator,
        entry: DruckKatalogConfigEntry,
        kind: str,
        data_key: str,
        name: str,
    ) -> None:
        super().__init__(coordinator, entry)
        self._data_key = data_key
        self._group = name
        label = "Hersteller" if kind == "brand" else "Material"
        self._attr_name = f"Bestand {label} {name}"
        # „+“ bleibt erhalten, sonst wären „PLA“ und „PLA+“ dieselbe ID
        self._attr_unique_id = f"{entry.entry_id}_{kind}_{slugify(name.replace('+', ' plus '))}"
        self._attr_icon = "mdi:factory" if kind == "brand" else "mdi:shape-outline"

    @property
    def available(self) -> bool:
        return super().available and self._group in self.coordinator.data[self._data_key]

    @property
    def native_value(self) -> float | None:
        g = self.coordinator.data[self._data_key].get(self._group)
        return g["grams"] if g else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        g = self.coordinator.data[self._data_key].get(self._group)
        if not g:
            return None
        return {
            "entries": g["entries"],
            "spools": g["spools"],
            "value_eur": g["value"],
            "filaments": g["filaments"],
        }
