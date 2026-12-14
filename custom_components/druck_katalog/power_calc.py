"""Strompreis und mittlere Leistung berechnen (ohne Home-Assistant-Abhängigkeiten)."""

from __future__ import annotations

from collections.abc import Sequence
from math import isfinite
from typing import Any

# Status der Drucker-Sensoren, bei denen gedruckt (bzw. vorbereitet) wird
ACTIVE_STATES = frozenset({"running", "prepare", "printing", "on"})
# Weniger Druckzeit in der Historie ergibt keinen brauchbaren Mittelwert
MIN_ACTIVE_SECONDS = 600

# Grenzen wie im Katalog
MAX_EUR_PER_KWH = 10.0
MIN_WATTS = 1.0
MAX_WATTS = 5000.0

_PRICE_FACTORS = {
    "€/kwh": 1.0,
    "eur/kwh": 1.0,
    "ct/kwh": 0.01,
    "cent/kwh": 0.01,
    "€/mwh": 0.001,
    "eur/mwh": 0.001,
}
_POWER_FACTORS = {"W": 1.0, "kW": 1000.0}


def number(value: Any) -> float | None:
    """Zahl aus einem Zustand; None bei unknown, unavailable und allem anderen."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if isfinite(result) else None


def price_in_eur_per_kwh(state: Any, unit: str | None) -> tuple[float | None, str | None]:
    """(Preis in €/kWh, None) oder (None, Grund)."""
    value = number(state)
    if value is None:
        return None, f"kein Zahlenwert ({state})"
    factor = _PRICE_FACTORS.get(str(unit or "").replace(" ", "").lower())
    if factor is None:
        return None, f"unbekannte Einheit „{unit or ''}“ (möglich: €/kWh, EUR/kWh, ct/kWh, Cent/kWh, €/MWh)"
    price = round(value * factor, 6)
    if not 0 <= price <= MAX_EUR_PER_KWH:
        return None, f"{price} €/kWh liegt außerhalb von 0 bis {MAX_EUR_PER_KWH:g}"
    return price, None


def power_factor(unit: str | None) -> float | None:
    """Faktor nach Watt; None bei unbekannter Einheit."""
    return _POWER_FACTORS.get(str(unit or "").strip())


def _merge(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for begin, end in sorted(intervals):
        if out and begin <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((begin, end))
    return out


def _segments(points: Sequence[tuple[float, Any]], start: float, end: float):
    """Aus Zustandswechseln (Zeit, Wert) Abschnitte (von, bis, Wert) im Fenster machen."""
    ordered = sorted(points, key=lambda p: p[0])
    for index, (when, value) in enumerate(ordered):
        begin = max(when, start)
        until = min(ordered[index + 1][0] if index + 1 < len(ordered) else end, end)
        if until > begin:
            yield begin, until, value


def mean_watts(
    power: Sequence[tuple[float, float | None]],
    statuses: Sequence[Sequence[tuple[float, str]]] | None,
    start: float,
    end: float,
    threshold: float,
    base_load: float = 0.0,
) -> float | None:
    """Zeitgewichteter Mittelwert der Leistung während des Druckens.

    power: Wechsel (Zeit in s, Watt oder None = nicht verfügbar).
    statuses: je Status-Sensor seine Wechsel (Zeit, Zustand); gezählt wird, wenn mindestens einer druckt.
    None = keine Status-Sensoren gewählt: dann zählen nur Zeiten mit Leistung über der Schwelle.
    base_load: Grundlast anderer Geräte an derselben Steckdose; wird je Abschnitt abgezogen (nie unter 0),
    die Schwelle gilt für den Rest.
    Ergebnis None, wenn weniger als MIN_ACTIVE_SECONDS zusammenkommen.
    """
    active: list[tuple[float, float]] | None = None
    if statuses is not None:
        active = _merge(
            [
                (begin, until)
                for sensor in statuses
                for begin, until, state in _segments(sensor, start, end)
                if str(state).lower() in ACTIVE_STATES
            ]
        )

    seconds = 0.0
    energy = 0.0
    first = 0  # erster Druckabschnitt, der noch nicht ganz vor dem Leistungsabschnitt liegt
    for begin, until, watts in _segments(power, start, end):
        if watts is None:
            continue
        if base_load:
            watts = max(watts - base_load, 0.0)
        if active is None:
            if watts > threshold:
                seconds += until - begin
                energy += watts * (until - begin)
            continue
        while first < len(active) and active[first][1] <= begin:
            first += 1
        index = first
        while index < len(active) and active[index][0] < until:
            overlap = min(until, active[index][1]) - max(begin, active[index][0])
            if overlap > 0:
                seconds += overlap
                energy += watts * overlap
            index += 1

    if seconds < MIN_ACTIVE_SECONDS:
        return None
    return energy / seconds
