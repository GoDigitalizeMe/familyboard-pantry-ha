# Familyboard Pantry für Home Assistant

Backend-Integration für eine Vorrats-/Lagerverwaltung auf Basis von
**[Grocy](https://grocy.info)**: jeder physische Lagerort in der
Speisekammer bekommt einen eigenen Barcode, der über einen
Bluetooth-Handscanner (als Tastatur, kein spezieller HA-Code nötig) mit
Produkten verknüpft wird — inklusive Mindesthaltbarkeitsdatum pro Eintrag.

Die passende Lovelace-Karte lebt in einem eigenen Repository:
👉 **[familyboard-pantry-card](https://github.com/GoDigitalizeMe/familyboard-pantry-card)**

## Architektur

- Diese Integration ist eine dünne Schicht über Grocys REST-API — Grocy
  selbst läuft mit voller eigener Oberfläche (z. B. als Home-Assistant-
  Add-on), diese Integration greift nur lesend/schreibend über die API zu.
- Grocy kennt selbst **keine** Barcodes für Lagerorte (nur eine benannte
  Liste von Orten, wählbar pro Einbuchung). Die Zuordnung
  „gescannter Barcode → Grocy-Lagerort" verwaltet ausschließlich diese
  Integration in einem eigenen Store, editierbar über den
  Verwalten-Modus der Karte (nicht über den Einrichtungsdialog, da neue
  Orte laufend dazukommen).
- Ein `DataUpdateCoordinator` fragt alle 5 Minuten den aktuellen Grocy-
  Bestand ab. Ist Grocy nicht erreichbar, schlägt der komplette Abruf fehl
  (Home Assistant versucht automatisch erneut) — Grocy ist die einzige
  Datenquelle dieser Integration.
- Produktsuche per Barcode, Neuanlage unbekannter Produkte (optional via
  [OpenFoodFacts](https://world.openfoodfacts.org) vorausgefüllt) und
  Einbuchen von Bestand laufen über eine WebSocket-API, die die Karte
  bedient.

## Installation

### Über HACS (empfohlen)

HACS → Integrationen → benutzerdefiniertes Repository hinzufügen:
`https://github.com/GoDigitalizeMe/familyboard-pantry-ha`, Kategorie
**Integration**. Danach Home Assistant **neu starten**.

### Manuell

1. Ordner `custom_components/familyboard_pantry` nach
   `config/custom_components/familyboard_pantry` kopieren.
2. Home Assistant neu starten.

## Einrichtung

Voraussetzung: eine laufende Grocy-Instanz mit einem API-Schlüssel
(Grocy → Einstellungen → API-Schlüssel verwalten).

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen** →
   „Familyboard Pantry" suchen.
2. Grocy-Basis-URL und API-Schlüssel eingeben.
3. Standard-Lagerort und Standard-Mengeneinheit auswählen (Fallback für
   neu angelegte Produkte) sowie die Anzahl Tage, ab denen ein Produkt als
   „bald ablaufend" markiert wird.
4. Fertig — es entsteht `sensor.<name>_vorrat`.

Installiere anschließend
**[familyboard-pantry-card](https://github.com/GoDigitalizeMe/familyboard-pantry-card)**
und wähle dort im Karten-Editor das eben entstandene Sensor-Entity aus.
Lagerort-Barcodes registrierst du danach direkt in der Karte (Modus
„Verwalten"): unbekannten Barcode scannen, Grocy-Lagerort zuweisen,
benennen.

## Wichtiger Hinweis zum aktuellen Stand

Diese Integration wurde **ohne Zugriff auf eine laufende Grocy-Instanz**
entwickelt (kein Docker auf der Entwicklungsmaschine verfügbar). Die
verwendeten API-Endpunkte und Feldnamen basieren auf bestem Wissen über
Grocys dokumentierte REST-API, sind aber **nicht gegen eine echte Instanz
verifiziert**. Stellen mit Unsicherheit sind im Code (`grocy_client.py`)
mit `NOT VERIFIED`-Kommentaren markiert, insbesondere:

- ob `/api/stock/entries` auf der installierten Grocy-Version existiert
  (sonst Fallback auf `/api/stock`),
- welche Felder beim Neuanlegen eines Produkts wirklich Pflicht sind,
- ob Barcodes über `product_barcodes` (neuere Grocy-Versionen) oder ein
  einzelnes `barcode`-Feld am Produkt (ältere Versionen) laufen,
- der genaue Aufbau des „Bestand hinzufügen"-Aufrufs
  (`transaction_type`, Standardwert für `purchased_date`).

**Nach der ersten Installation gegen eine echte Grocy-Instanz testen** und
`grocy_client.py` bei Abweichungen entsprechend anpassen.
