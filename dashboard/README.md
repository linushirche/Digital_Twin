# Customer 360 – Beratungscockpit (Streamlit-Prototyp)

Klickbarer Prototyp für Versicherungsberater: priorisierte Kundenliste, Kundendetail mit
wichtigster Empfehlung, Begründung („Warum sehe ich das?“), Gesprächsvorbereitung,
aktueller Absicherung und Ereignis-Timeline. Die Daten kommen aus den Digital Twins (`../digital_twin.py`)
und sind **synthetisch**.

Fachliche Reihenfolge: **1. Prävention → 2. Deckungslücke → 3. Cross-Sell** (Fürsorge vor Vertrieb).

Installation und Start: siehe [README im Projektordner](../README.md).

## Aufbau

| Datei | Inhalt |
|---|---|
| `app.py` | Einstiegspunkt: Seitenkonfiguration, Laden von CSS/Daten, Layout |
| `state.py` | `st.session_state` und Klick-Callbacks (Kunde, Versicherung, Gesprächsvorbereitung) |
| `data/twin_data.py` | Baut aus den Twin-Ergebnissen die Kunden für die Oberfläche (je Sprache, gecacht) |
| `data/view_models.py` | Datenmodell der Oberfläche (Dataclasses, Kategorien, Status) |
| `components/layout.py` | CSS-Einbindung, linke Navigation, Kopfbereich |
| `components/customer_list.py` | Priorisierte, klickbare Kundenkarten: ohne Auswahl in voller Breite, mit Auswahl als Baum unter „Übersicht“ in der Sidebar |
| `components/customer_detail.py` | Kundendetail: Kopf, nächster Schritt, Gesprächsvorbereitung; darunter Umschalter **Personen-Twin** (Haftpflicht, Kfz, Lebensereignisse, Life-Event-Prognosen, ähnliche Kunden) und **Wohn-Twin** (Gebäude mit 3D-Vorschau, Hausrat, Elementar, Schäden und Meldungen, Gefahren-Prognosen, Region, 3D) |
| `components/twin_view.py` | Vergleich mit allen Twins im Bestand: Prognosen je Gruppe (Gefahren bzw. Life Events) und ähnlichste Twins |
| `components/coverage_detail.py` | Versicherungsdetailseite: Kennzahlen, Content Enrichment, Begründung, offene Informationen, Handlungsempfehlung |
| `components/house_view.py` | Reiter „Haus-Twins 3D“ im Wohn-Twin: Gebäude in Erlangen als 3D-Quader (pydeck), Kundenhaus hervorgehoben, digitale Blitzableiter, Live-Risiko und Prognose; dazu die feste 3D-Vorschau neben den Gebäudefakten; Logik in `../house_twins.py` |
| `components/ui.py` | Symbole (Inline-SVG), HTML-Ausgabe, Statusanzeige |
| `i18n.py` | Sprachumschaltung Deutsch/Englisch: `t()` für Oberflächentexte, `tr()` für feste Einzelbegriffe; alle Texte stehen in `../texts.toml` |
| `styles/dashboard.css` | Design-Tokens und gesamtes Styling |
| `.streamlit/config.toml` | Erzwingt das helle Theme |

## Sprache

Der Button unter der linken Navigation schaltet zwischen Deutsch und Englisch um; Auswahl und
geöffnete Seite bleiben dabei erhalten.

Alle Texte stehen in **`texts.toml`** im Projektordner, Deutsch und Englisch nebeneinander:
`schluessel = { de = "…", en = "…" }`. Kundendaten und Engine-Ergebnisse werden je Sprache gebaut
(`DigitalTwin(..., lang=...)`), Sätze mit Zahlen sind Vorlagen mit Platzhaltern.

- **Neuer Oberflächentext:** Eintrag unter `[ui]` in `texts.toml`, im Code `t("schlüssel")`.
- **Neuer Text der Engine** (Gefahr, Treiber, Empfehlung): Schlüssel in `config.toml`, Text unter `[engine.*]`.
- **Fester Einzelbegriff** aus einer Code-Konstante (z. B. Status „Geschützt“): unter `[glossary]`; was über
  `esc()` ausgegeben wird, läuft automatisch durch `tr()`.
- `../test_texts.py` prüft, dass jeder Eintrag beide Sprachen und dieselben Platzhalter hat und kein Schlüssel fehlt.

## Erweiterung

- **Neue Empfehlung, Gefahr oder neuer Text:** in `../config.toml` und `../texts.toml`, die Oberfläche übernimmt sie.
- **Wie Twin-Ergebnisse auf die Oberfläche kommen:** `_build_customer()` in `data/twin_data.py`.
- **Wahrscheinlichkeiten auf der Versicherungsseite:** `Coverage.signals` (`Signal`), sortiert nach Wahrscheinlichkeit,
  die drei wichtigsten sichtbar. Farbe: ab 80 % rot, ab 50 % orange, darunter blau.
- **Begründungen, Kennzahlen, Empfehlung:** `Coverage.reasons`, `kpis`, `action_title`, `recommendation`, `benefit`;
  fehlen sie, setzt `Coverage.__post_init__` Standardwerte je Status.
