# Digital Twin – Beratungscockpit (Allianz × Uni)

Ein Berater öffnet den digitalen Zwilling eines Kunden und sieht aus Lebenslage, Haus und Umgebung,
welche Risiken kommen, wo Deckung fehlt und was er anbieten sollte.
**Regeln entscheiden, die KI erklärt nur.** Demo-Kundin: Anna Schneider (C0021), Drehbuch in
[dashboard/DEMO.md](dashboard/DEMO.md).

## Start

Python 3.10–3.13, im Projektordner:

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd dashboard && streamlit run app.py                    # http://localhost:8501
```

Im Ordner `dashboard/` starten, sonst fehlt das helle Design aus `.streamlit/config.toml`.
Das Kundenportal startet genauso aus `customer_portal/`.

KI-Bericht und Chat brauchen eine Datei `.env` im Projektordner (nicht eingecheckt) mit **einer** der Zeilen
`ANTHROPIC_API_KEY=…` oder `OPENROUTER_API_KEY=…`. Ohne Key zeigt das Dashboard den regelbasierten Leitfaden.

## Aufbau

| Datei | Inhalt |
|---|---|
| `config.toml` | alle Raten, Faktoren und Empfehlungsregeln |
| `texts.toml` | alle angezeigten Texte, Deutsch und Englisch nebeneinander |
| `digital_twin.py` | Rule-Engine: Risiken, Life-Event-Prognosen, Empfehlungen, nächster Schritt |
| `models.py`, `data_loader.py` | Datenobjekte und Laden der CSVs aus `generated_demodata/` |
| `similarity.py`, `twin_comparison.py` | ähnliche Kunden, Vergleich mit dem Bestand |
| `forecast.py`, `geo_heatmap.py` | regionale Trends je Bundesland, Heatmap mit Zeitschieber |
| `house_twins.py`, `sensor_feed.py` | 3D-Haus-Twins in Erlangen mit Live-Blitzrisiko, simulierte Blitzableiter-Meldungen |
| `chat.py` | KI-Bericht und Chat (formuliert nur, entscheidet nichts) |
| `texts.py` | liest `texts.toml` |
| `interface.py` | Kommandozeile: Twin-Ergebnisse eines Kunden ausgeben (`python interface.py C0021`) |
| `dashboard/` | Berater-Dashboard (Streamlit), siehe unten |
| `customer_portal/` | Kundenportal (Streamlit), nicht Teil der Hauptdemo |
| `tools/fetch_osm_buildings.py` | Gebäudegrundrisse für Erlangen neu laden |

## Dashboard

Priorisierte Kundenliste (Kundenbindung → Prävention → Deckungslücke → Cross-Sell), Kundendetail mit nächstem Schritt,
Belegen und Gesprächsvorbereitung, darunter **Personen-Twin** und **Wohn-Twin**, Versicherungsdetailseiten.

| Datei in `dashboard/` | Inhalt |
|---|---|
| `app.py` | Einstieg: Seite, Layout, macht den Projektordner importierbar |
| `state.py` | `st.session_state` und Klick-Callbacks |
| `data/twin_data.py` | baut aus den Twin-Ergebnissen die Kunden für die Oberfläche (je Sprache, gecacht) |
| `data/view_models.py` | Datenmodell der Oberfläche (Kunde, Versicherung, Ereignis, Kategorien, Status) |
| `components/layout.py`, `customer_list.py` | Navigation, Kopfbereich, priorisierte Kundenkarten |
| `components/customer_detail.py` | Kundendetail mit Personen-Twin und Wohn-Twin |
| `components/coverage_detail.py` | Versicherungsdetailseite: Kennzahlen, Wahrscheinlichkeiten, Begründung, Empfehlung |
| `components/twin_view.py` | Prognosen im Vergleich zum Bestand, ähnlichste Twins |
| `components/region_view.py`, `region_timeline.py` | Reiter „Regionale Risiken“: Heatmap und Zeitachse |
| `components/house_view.py` | Reiter „Haus-Twins 3D“ (Karte, Haus-Karte, Demo-Zeitablauf) |
| `components/ai.py`, `ui.py` | KI-Bericht und Chat, Symbole und HTML-Bausteine |
| `i18n.py` | aktive Sprache: `t("schlüssel")` für Oberflächentexte, `tr()` für feste Begriffe |
| `styles/dashboard.css`, `.streamlit/config.toml` | Styling, helles Theme |

**Sprache:** Der Button unten in der Navigation schaltet Deutsch/Englisch. Alle Texte stehen in `texts.toml`
(`schluessel = { de = "…", en = "…" }`): Oberflächentexte unter `[ui]`, Engine-Texte unter `[engine.*]`,
feste Begriffe aus Code-Konstanten unter `[glossary]`. Sätze mit Zahlen sind Vorlagen mit Platzhaltern.

## Engine benutzen und erweitern

```python
from data_loader import load_customer
from digital_twin import DigitalTwin
twin = DigitalTwin(load_customer("C0021"), lang="en")   # ohne lang: Deutsch
twin.risks(); twin.predicted_events(); twin.recommendations(); twin.next_best_action()
```

Alles Fachliche steht in `config.toml`, jeder Eintrag hat einen `key`; der Text dazu steht unter demselben Schlüssel in `texts.toml`.

- **Gefahr / Life Event:** Block `[hazards.xyz]` bzw. `[life_events.xyz]` mit `base_per_month` und `factors`.
- **Treiber:** `{ key = "…", when = "…", factor = … }`, Text unter `[engine.driver]`.
- **Empfehlung:** `[[recommendations]]` mit `key` und `when`, Produktname unter `[engine.product]`, Begründung unter `[engine.rec]`.
- Rechnung: `p_12m = 1 - (1 - base_per_month × alle zutreffenden Faktoren)^12`. Was in `when` erlaubt ist, steht oben in `config.toml`.
- Neue Eingabefelder: Dataclass in `models.py`, Loader in `data_loader.py`, dann in `config.toml` nutzen.

## Haus-Twin mit digitalem Blitzableiter

Echte Grundrisse aus OpenStreetMap werden zu 3D-Häusern. Allianz-Häuser haben einen Blitzableiter, der Einschläge meldet.
Aus den Meldungen der Nachbarn berechnet der Twin für jedes Haus das Einschlagrisiko der nächsten 10 Minuten und wann das
Gewitter ankommt, auch für Häuser ohne eigenen Sensor wie Annas. Die Meldungen liest das Dashboard aus
`generated_demodata/lightning_reports.csv` (in echt käme das aus dem IoT-Hub). `sensor_feed.py` schreibt die Datei
bei Bedarf neu. Im Dashboard: Wohn-Twin → Reiter „Haus-Twins 3D“. Gebäudedaten © OpenStreetMap-Mitwirkende, ODbL.

## Was echt ist, was angenommen

| Echt | Angenommen (Demo) |
|---|---|
| Gebäudegrundrisse Erlangen (OpenStreetMap) | alle Kunden-, Schaden-, Ereignis- und Katastrophendaten in `generated_demodata/` (synthetisch) |
| Fangfläche nach IEC 62305-2 | Faktoren und Raten in `config.toml`: geschätzt, nicht kalibriert |
| | Regionale Trends: `REGION_TREND` in `forecast.py` von Hand gesetzt, Verlauf synthetisch plus Schadendaten |
| | Heatmap-Punktwolken um Großstädte (`geo_heatmap.py`) |
| | Gewitter, Allianz-Anteil 45 % und Sensorausstattung (Konstanten oben in `house_twins.py`) |

## Tests

```bash
python test_texts.py          # Texte vollständig, beide Sprachen, Engine läuft für alle Kunden
python house_twins.py         # Haus-Twins und Blitzrisiko
python test_chat.py C0021     # KI-Chat, braucht API-Key
```
