# Druck-Katalog für Home Assistant

Home-Assistant-Integration für den **Druck-Katalog**, eine selbst gehostete Web-App zur Verwaltung
von 3D-Druck-Filamenten, Druckdateien und Druckprotokollen. Sie liest die Daten eines
Katalog-Benutzers und stellt sie als Sensoren bereit: Filamentbestand, Lagerwert, Bestand je Hersteller
und Material, Druckstatistik und mehr.

> Die Integration braucht einen laufenden Druck-Katalog (Version 1.2 oder neuer, mit Benutzertrennung)
> und ein Konto darin. Jeder Benutzer sieht nur seine eigenen Daten.

## Installation über den Marketplace (Home Assistant 2026.11 und neuer)

Seit 2026.11 ersetzt der eingebaute **Marketplace** HACS. Er steht unter Einstellungen → **Marketplace**.

1. Einstellungen → Marketplace öffnen und den Hinweis zu Community-Projekten lesen und bestätigen (beim ersten Mal).
2. Für eigene Repositories ein GitHub-Konto im Marketplace verbinden, dann **Add from link** wählen
   und `https://github.com/firesanichris/druck-katalog` eintragen.
3. „Druck-Katalog“ installieren und Home Assistant neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Druck-Katalog**.

## Installation über HACS (Home Assistant 2026.10 und älter)

1. HACS öffnen → Menü (⋮) → **Benutzerdefinierte Repositories**.
2. Repository `https://github.com/firesanichris/druck-katalog` eintragen, Kategorie **Integration**.
3. „Druck-Katalog“ installieren und Home Assistant neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Druck-Katalog**.

## Manuelle Installation

1. Ordner `custom_components/druck_katalog` nach `<HA-Config>/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Druck-Katalog**.

## Einrichtung

Bei der Einrichtung werden Adresse des Katalogs, Benutzername und Passwort abgefragt.
Pro Katalog-Benutzer kann ein eigener Eintrag angelegt werden.

Die Rolle „Nur lesen“ genügt, die Integration liest nur. Das Passwort wird im Config-Entry
von Home Assistant gespeichert (nötig, weil die Katalog-Sitzung nach 14 Tagen abläuft).
Verlangt der Katalog ein neues Passwort („beim ersten Anmelden ändern“), erst im Katalog ändern;
Home Assistant fragt dann per Reparatur-Hinweis nach dem neuen Passwort.

Optionen (Zahnrad am Eintrag): Schwelle für „fast leer“ (Standard 250 g) und Abfrageintervall (Standard 5 min).

## Entitäten

| Entität | Wert | Besonderheit |
|---|---|---|
| Filamente | Anzahl aktiver Einträge (nicht „leer“) | Attribut `filaments`: Liste mit Marke, Material, Farbe, Rest, %, Wert |
| Spulen | Summe der Spulen | |
| Restbestand | g | alle aktiven Filamente |
| Lagerwert | EUR | wie in der Filament-Übersicht: Preis ÷ Spulengewicht × Restgramm, Status „leer“ ausgenommen |
| Durchschnittspreis je kg | EUR/kg | nur Filamente mit Preis |
| Filamente fast leer | Anzahl | Attribut `low_filaments`; nur Filamente mit eingetragenem Restgewicht |
| Filamente leer | Anzahl | Status „leer“ |
| Niedrigster Bestand | Name | Attribute `remaining_g`, `percent` |
| Hersteller / Materialien | Anzahl | Attribute `brands` / `materials` mit g, Wert, Filamentliste je Gruppe |
| Bestand Hersteller *X*, Bestand Material *Y* | g | je ein Sensor pro Hersteller/Material, entstehen automatisch |
| Drucke / Drucke letzte 30 Tage | Anzahl | |
| Druckzeit gesamt, Verbrauch gesamt | h, g | |
| Erfolgsquote | % | Anteil Druckprotokoll-Einträge mit Ergebnis „erfolgreich“ |
| Letzter Druck | Datum | Attribute `title`, `printer`, `grams`, `result` |
| Drucker | Anzahl | Attribut `printers` mit Drucken und Stunden je Drucker |
| Druckdateien | Anzahl | |

Filamente ohne eingetragenes Restgewicht gelten als „Bestand unbekannt“: Sie zählen nicht zum
Restbestand und Lagerwert und nicht als „fast leer“. Das Restgewicht im Katalog pflegen, damit die Werte vollständig sind.

Die Entity-IDs enthalten den Katalog-Benutzernamen, z. B. `sensor.druck_katalog_max_lagerwert`.
Liegt das Gerät in einem Bereich (z. B. „Büro“), steht dieser davor: `sensor.buro_druck_katalog_max_lagerwert`.

## Dashboard-Vorschlag

Siehe [`dashboard-beispiel.yaml`](dashboard-beispiel.yaml). Benutzername (und ggf. Bereich) in den
Entity-IDs an die eigene Installation anpassen.

## Hinweise

- Die Integration fragt den Katalog per Polling ab (`cloud_polling`), Standard alle 5 Minuten.
- Fehler und Fragen bitte als [Issue](https://github.com/firesanichris/druck-katalog/issues) melden.
