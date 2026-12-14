# Customer 360 – Beratungscockpit (Streamlit-Prototyp)

Klickbarer Prototyp für Versicherungsberater: priorisierte Kundenliste, Kundendetail mit
wichtigster Empfehlung, Begründung („Warum sehe ich das?“), Gesprächsvorbereitung,
aktueller Absicherung und Ereignis-Timeline. Alle Daten sind **synthetisch**.

Fachliche Reihenfolge: **1. Prävention → 2. Deckungslücke → 3. Cross-Sell** (Fürsorge vor Vertrieb).

## Installation

Voraussetzung: Python 3.10–3.13.

```bash
cd dashboard
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Start

```bash
cd dashboard
streamlit run app.py
```

Die App öffnet sich unter <http://localhost:8501>. Wichtig: im Ordner `dashboard/` starten,
damit `.streamlit/config.toml` (helles Design) geladen wird.

Alternativ mit [uv](https://docs.astral.sh/uv/):
`uv run --python 3.12 --with-requirements requirements.txt streamlit run app.py`

## Aufbau

| Datei | Inhalt |
|---|---|
| `app.py` | Einstiegspunkt: Seitenkonfiguration, Laden von CSS/Daten, Layout |
| `state.py` | `st.session_state` und Klick-Callbacks (Kunde, Versicherung, Gesprächsvorbereitung) |
| `data/mock_data.py` | Datenmodell (Dataclasses) und synthetische Kunden |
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

- **Echte Daten / Digital Twin:** `get_customers()` in `data/mock_data.py` ersetzen, z. B. durch
  eine Umwandlung von `DigitalTwin.recommendations()` aus `../interface.py` in `Customer`-Objekte.
  Die Kategorien heißen bereits gleich (`prevention`, `gap`, `cross_sell`).
- **Content Enrichment / Wahrscheinlichkeiten:** `Coverage.signals` mit `Signal(titel, wahrscheinlichkeit, merkmale, symbol)`
  befüllen. Die Detailseite sortiert nach Wahrscheinlichkeit, zeigt die drei wichtigsten und klappt den Rest auf.
  Farbe: ab 80 % rot, ab 50 % orange, darunter blau. Wahrscheinlichkeiten erscheinen bewusst nur auf der Detailseite.
- **Begründungen:** `Coverage.reasons` (`Reason`) – aufklappbar unter „Warum diese Einschätzung?“.
- **Kennzahlen und Empfehlung:** `Coverage.kpis`, `action_title`, `recommendation`, `benefit`, `action_category`.
  Fehlen sie, setzt `Coverage.__post_init__` passende Standardwerte je Status.
- **Weitere Kunden:** zusätzlichen `Customer(...)` in `CUSTOMERS` anlegen – Liste, Zähler im Kopfbereich
  und Detailansicht passen sich automatisch an.
- **Versicherungsdetailseite:** `render_coverage_detail()` in `components/customer_detail.py` ist der
  Andockpunkt (später z. B. als eigene Seite über `st.navigation`).
