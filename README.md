# Digital Twin – Schnittstelle

| Datei | Wer | Inhalt |
|---|---|---|
| `models.py` | beide lesen | Eingabe- und Ausgabe-Datenobjekte |
| `data_loader.py` | KI-Gruppe | CSV-Dateien laden und `Customer`-Objekte erstellen |
| `digital_twin.py` | KI-Gruppe | Risiko-, Life-Event- und Empfehlungslogik |
| `interface.py` | UI-Gruppe | Kunden auswählen und Twin-Ergebnisse ausgeben |
| `config.toml` | KI-Gruppe | alle Raten, Faktoren, Regeln |
| `texts.toml` | beide | alle angezeigten Texte, Deutsch und Englisch (`texts.py` liest sie, `test_texts.py` prüft sie) |
| `example.py` | UI-Gruppe als Vorlage | zeigt jeden Aufruf einmal |

## Für die UI-Gruppe

```python
from digital_twin import DigitalTwin
from data_loader import load_customer
from models import IoT
twin = DigitalTwin(load_customer("C0010", iot=IoT(...), contracts=[...]))
```

Die CSV-Dateien liegen in `generated_demodata/`; `load_customer()` verwendet diesen Ordner standardmäßig. Ein alternatives Verzeichnis kann mit `folder=...` übergeben werden.

| Aufruf | Rückgabe |
|---|---|
| `twin.person`, `twin.house`, `twin.iot` | Eingabeobjekte, z. B. `twin.person.age`, `twin.house.riskzone` |
| `twin.has("elementar")` | bool |
| `twin.days_since("kind")` | Tage oder None |
| `twin.risks()` | dict Gefahr → `Risk(label, p_12m, expected_damage_eur, drivers)` |
| `twin.predicted_events()` | dict Event → `EventPrediction(label, p_12m, drivers)` |
| `twin.recommendations()` | Liste `Recommendation(priority, category, product, reason)`, sortiert |

`category` ist `prevention`, `gap` oder `cross_sell` → Farbe in der UI. `drivers` ist die Erklärung.

## Für die KI-Gruppe

Alles in `config.toml`:

- **Neue Gefahr**: Block `[hazards.xyz]` mit `base_per_month`, `avg_damage_eur`, `factors`
- **Neues Life Event**: Block `[life_events.xyz]` mit `base_per_month`, `factors` (Prognose) und eine
  `[[recommendations]]`-Regel, die greift, wenn das Event gemeldet wurde, z. B. `when = "recent('xyz', 365)"`.
  Schlüssel wie in `life_events.csv`; den Namen in `texts.toml` unter `[engine.event]` eintragen (de und en).
  Vorhanden: `kind`, `auto`, `moving_home`, `household_change`, `new_pet`, `mobility_change`, `home_renovation`,
  `marriage`, `retirement`; gemeldete Risikosignale `weather_risk` und `burglary_risk` (erhöhen Hochwasser bzw. Einbruch)
  sowie `behavior_change`. Ältere Portal-Schlüssel (`umzug`, `heirat`, `hund`) werden beim Laden umgeschrieben.
- **Neue Empfehlung**: `[[recommendations]]` mit `key` und `when` (Python-Ausdruck); Produktname unter
  `[engine.product]` und Begründung (f-String) unter `[engine.rec]` in `texts.toml`, jeweils de und en
- **Neuer Treiber**: `{ key = "…", when = "…", factor = … }`, Text unter `[engine.driver]`
- **Zahlen ändern**: direkt im Block; **Texte ändern**: in `texts.toml`

Rechnung: `p_12m = 1 - (1 - base_per_month × alle zutreffenden Faktoren)^12`.
Faktor < 1 senkt, > 1 erhöht. Was in `when` und in den Begründungen erlaubt ist, steht oben in `config.toml`.
`DigitalTwin(customer, lang="en")` liefert alle Texte auf Englisch; ohne `lang` Deutsch.
Nach Textänderungen: `.venv/bin/python test_texts.py`.

Neue Eingabefelder (z. B. Wassersensor): Dataclass in `models.py` erweitern, Loader in `data_loader.py` anpassen, dann in `config.toml` nutzen.

## Demo-Daten erweitern

```powershell
python generate_demodata.py --target 250 --seed 42
```

`generate_demodata.py` erzeugt **insgesamt 250 Kunden**, jeweils mit einem Haus und einer variablen Anzahl von Lebensereignissen. Es braucht keine neuen Pakete. Standardausgabe ist der neue Ordner `generated_demodata_250/`; die Originaldateien bleiben unverändert. Ein vorhandener Ausgabeordner wird nicht überschrieben.

Das Skript zieht vorhandene Kunden-/Hausprofile als Vorlagen und variiert Geburtsdatum, Kundeneintritt, Baujahr und Ereignisse. Ort, PLZ und Bundesland bleiben zusammen; Altersgruppe, Beruf und Finanzsituation werden gemeinsam übernommen. Baujahre und Eintrittsdaten erhalten begrenztes Gauß-Rauschen, keine geografische Noise-Map. Bestehende Zeilen bleiben einschließlich möglicher Unstimmigkeiten erhalten. Gleiche Eingaben, gleicher Seed und gleicher Stichtag ergeben dieselben CSV-Inhalte.

```powershell
python generate_demodata.py --target 500 --seed 7 --output generated_demodata_500
```

`--source` wählt den Quellordner. `--as-of YYYY-MM-DD` setzt den Stichtag; Standard ist der Twin-Stichtag aus `models.TODAY` (aktuell 2026-10-23), nicht das Systemdatum. Ein anderer Stichtag stellt die Twin-Engine nicht automatisch um.

Der Dashboard-Bestand bleibt unverändert, bis die drei erzeugten CSVs nach einer Sicherung in `generated_demodata/` übernommen werden. Einzelne Kunden können mit `load_customer(..., folder=...)` aus der Ausgabe geladen werden; die bestehende Twin-Ähnlichkeitssuche verwendet jedoch weiterhin den Standardordner.

Zusätzliche Quelldateien wie `incidents.csv` werden unverändert kopiert, nicht hochgerechnet. Die Daten eignen sich für UI-Demos und Tests, nicht als repräsentative Bevölkerung oder zum Validieren von Risikoprognosen. Eine räumliche Noise-Map wäre erst für gezielt simulierte regionale Risikofelder sinnvoll.

## Haus-Twins mit digitalem Blitzableiter (Demo Erlangen)

`house_twins.py` macht aus echten Gebäudegrundrissen (OpenStreetMap, `generated_demodata/erlangen_buildings.json`)
Haus-Twins als 3D-Quader und berechnet ein Live-Blitzrisiko für ein simuliertes Gewitter. Anzeige im Dashboard:
Umschalter **Wohn-Twin → Reiter Haus-Twins 3D**.

- **Quader:** Länge und Breite aus dem Grundriss, Höhe aus den Geschossen (Kundendaten aus `houses.csv`, sonst OSM, sonst Annahme).
- **Fangfläche nach IEC 62305-2** aus L × B × H: so gehen die Hausmaße ins Risiko ein.
- **Digitaler Blitzableiter:** meldet Einschläge ins eigene Haus. Aus den Meldungen im Umkreis entsteht für jedes Haus
  eine Live-Dichte, daraus die Einschlag-Wahrscheinlichkeit und über die Zugbahn eine Prognose.
- **Kundenbezug:** Der Reiter zeigt oben, wessen Haus wir ansehen (der Kunde aus dem Dashboard), markiert es auf der
  Karte blau mit Namensschild und zeigt seinen Haus-Twin direkt neben der Karte. Ein Klick auf ein anderes Haus zeigt
  dessen Twin, „Zurück“ führt wieder zum Kundenhaus.
- **Demo-Zeitablauf:** Die Karte spielt das Gewitter von selbst ab (Einstieg 17:45 Uhr, eine Minute je 1,2 s,
  dann in Schleife über den Zeitraum von `lightning_reports.csv`: eine Minute vor der ersten Meldung bis 5 Minuten nach
  der letzten), aktuelles Risiko als Farbe. Der Kasten über der Karte zeigt Uhrzeit und Fortschritt und hat
  Pause/Start (Konstanten oben in `dashboard/components/house_view.py`).
- **Nur Allianz-Kunden melden:** Blitzableiter haben nur Allianz-Häuser: alle Demo-Kunden aus `customers.csv` (außer
  Anna) plus 45 % der übrigen Wohngebäude als Kunden ohne Detailprofil. Gewerbe, öffentliche Gebäude und Nicht-Kunden
  melden nichts, bekommen aber aus dem Kundennetz ebenfalls ein Risiko.
- **Demo-Geschichte (Anna, C0021, Bismarckstraße 6):** Anna ist Allianz-Kundin ohne Blitzableiter. Ab 17:45 melden
  Kunden auf der Zugbahn Einschläge; das Gewitter erreicht Anna laut Prognose in 6, dann 4, dann 2 Minuten. Um 17:47
  liegt ihr Risiko über 5 % und der Berater kann sie warnen.
- **Meldungen aus einer Datei (simulierter IoT-Eingang):** `sensor_feed.py` schreibt die Einschläge, die die
  Blitzableiter während des simulierten Gewitters melden würden, nach `generated_demodata/lightning_reports.csv`
  (Zeit, Sensor, Haus, Kunde, Stromstärke, Ort). Der Haus-Twin rechnet nur mit dieser Datei; in echt käme sie aus dem
  IoT-Hub. Das Dashboard schreibt sie selbst neu, wenn sie fehlt oder Gebäude, Kunden oder Code neuer sind;
  von Hand: `python sensor_feed.py`. Neben der Karte zeigt „Eingang Blitzableiter“ die jüngsten Meldungen.
- Alle Annahmen stehen als Konstanten oben in `house_twins.py`. Test: `python house_twins.py`.
- Grundrisse neu laden (anderer Ausschnitt): `python tools/fetch_osm_buildings.py --bbox S W N E`. Daten © OpenStreetMap-Mitwirkende, ODbL.

## Nicht im Scope
Kein ML, kein LLM in der Entscheidung. Faktoren sind geschätzt, nicht kalibriert.
