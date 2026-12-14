# Druck-Katalog für Home Assistant

Home-Assistant-Integration für den **Druck-Katalog**, eine selbst gehostete Web-App zur Verwaltung
von 3D-Druck-Filamenten, Druckdateien und Druckprotokollen. Sie liest die Daten eines
Katalog-Benutzers und stellt sie als Sensoren bereit: Filamentbestand, Lagerwert, Bestand je Hersteller
und Material, Druckstatistik und mehr. Auf Wunsch sendet sie Strompreis und durchschnittliche
Leistung beim Drucken an den Katalog, damit er die Stromkosten je Druck berechnen kann.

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

Die Rolle „Nur lesen“ genügt für die Sensoren. Außer den Stromwerten (siehe unten, freiwillig) schreibt
die Integration nichts in den Katalog. Das Passwort wird im Config-Entry
von Home Assistant gespeichert (nötig, weil die Katalog-Sitzung nach 14 Tagen abläuft).
Verlangt der Katalog ein neues Passwort („beim ersten Anmelden ändern“), erst im Katalog ändern;
Home Assistant fragt dann per Reparatur-Hinweis nach dem neuen Passwort.

Optionen (Zahnrad am Eintrag): Schwelle für „fast leer“ (Standard 250 g), Abfrageintervall (Standard 5 min)
und die freiwilligen Felder für die Stromwerte.

## Strompreis und Verbrauch an den Katalog senden

Ab Integration 1.1.0 und **Druck-Katalog 1.3**. Die Richtung ist immer Home Assistant → Katalog: Der
Katalog greift nie auf Home Assistant zu und braucht kein Token.

| Option | Bedeutung |
|---|---|
| Strompreis (Entität) | `sensor`, `input_number` oder `number` mit €/kWh, EUR/kWh, ct/kWh, Cent/kWh oder €/MWh |
| Leistungssensor | `sensor` mit Geräteklasse `power` (W oder kW), z. B. die Messsteckdose des Druckers |
| Grundlast anderer Geräte abziehen (W) | freiwillig, 0 bis 5000; leer oder 0 = kein Abzug (siehe unten) |
| Status-Sensoren der Drucker | freiwillig, mehrere möglich; gezählt wird bei `running`, `prepare`, `printing` oder `on` |
| Schwelle | nur ohne Status-Sensor: Zeiten mit mehr als so vielen Watt gelten als Druckzeit (Standard 40 W) |

- Die **Watt** sind der zeitgewichtete Mittelwert während des Druckens aus dem Verlauf der letzten 10 Tage
  (Recorder), nie der Momentanwert. Bei weniger als 10 Minuten Druckzeit wird nichts gesendet.
  Wähle nur Status-Sensoren von Druckern, die an der gemessenen Steckdose hängen.
- Hängt außer dem Drucker noch etwas dauerhaft an der Steckdose (z. B. ein Server mit rund 20 W), trage
  dessen Leistung als **Grundlast** ein. Sie wird von jedem Messwert abgezogen (nie unter 0), bevor gemittelt
  wird; die Schwelle gilt für den Rest. Bleibt weniger als 1 W übrig, werden keine Watt gesendet (Hinweis im
  Log). Im Katalog steht der Abzug hinter dem Namen des Sensors.
- Gesendet wird beim Start, nach einer Änderung der Optionen, bei jeder Preisänderung und sonst stündlich.
- Im Katalog sind die betroffenen Felder unter „Einstellungen“ dann gesperrt. „Von Hand eingeben“ löst die
  Verbindung, bis die Integration wieder sendet. Dauerhaft abschalten: Entität in den Optionen abwählen.
- **Vor dem ersten Einrichten beachten:** Sobald der Katalog zum ersten Mal einen Strompreis bekommt, erhalten
  alle bisherigen Drucke dieses Benutzers Preis und Watt fest zugeschrieben. Das lässt sich in der Oberfläche
  nicht zurücknehmen. Kann noch keine Watt-Zahl berechnet werden, gilt die im Katalog eingetragene
  (Standard 100 W), also diese vorher prüfen. Bei der Rolle „Nur lesen“ werden keine Drucke geändert.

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

- Mehrere Katalog-Benutzer: Jeder Eintrag hat seine eigenen Optionen und sendet nur für seinen Benutzer.
- Die Integration fragt den Katalog per Polling ab (`cloud_polling`), Standard alle 5 Minuten.
- Fehler und Fragen bitte als [Issue](https://github.com/firesanichris/druck-katalog/issues) melden.
