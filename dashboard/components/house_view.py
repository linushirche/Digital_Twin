"""
Reiter „Haus-Twins 3D“ im Digital Twin: echte Gebäude in Erlangen als 3D-Quader, digitale Blitzableiter
und ein Live-Lagebild eines simulierten Gewitters. Die Rechenlogik steht in ../house_twins.py.

Ablauf: Oben steht, wessen Haus wir ansehen (der Kunde aus dem Dashboard). Die Karte spielt das Gewitter ohne
Steuerpanel von selbst in Schleife ab. Das Lagebild jeder Minute
entsteht nur aus den Meldungen der Blitzableiter; die Karte zeigt das Einschlagrisiko jedes Hauses als Farbe
oder als Höhe + Farbe. Ein Klick auf ein anderes Haus öffnet dessen Twin neben der Karte.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

from data.twin_data import get_customers
from i18n import lang, t

sys.path.append(str(Path(__file__).resolve().parents[2]))
import house_twins as ht  # noqa: E402
import texts  # noqa: E402
import sensor_feed  # noqa: E402

# Farben je Risikostufe (niedrig, erhöht, hoch, sehr hoch); Stufe steht zusätzlich im Tooltip und in der Tabelle.
# Risiko: unter 1 % neutral, darüber eine einzige warme Skala (ohne Gelb, damit nichts mit dem Einschlag verwechselt wird)
LEVEL_COLORS = [[226, 232, 240], [253, 186, 116], [249, 115, 22], [220, 38, 38]]
ALLIANZ_BLUE = [0, 55, 129]
# Rückseiten der Hausquader nicht zeichnen (deck.gl 9 / luma.gl: cullMode), gilt für alle Haus-Layer
CULL_BACK = {"cullMode": "back"}
FOCUS_HOUSE = [120, 166, 226]           # Kundenhaus: Pastellton von ALLIANZ_BLUE (gleicher Farbton, 214°)
# Jede Bedeutung hat eine eigene Farbe: Blau nur für das Kundenhaus, Grün für Blitzableiter, Violett für das Gewitter.
SENSOR_GREEN = [22, 163, 74]
# Einschlag: in der Minute des Einschlags pulsiert das getroffene Haus schnell zwischen Gelb und Weiß (je Einzelbild),
# danach verblasst es über zwei Minuten zurück zur Risikofarbe.
STRIKE_COLOR = [255, 230, 0]
STRIKE_WHITE = [255, 255, 255]
STRIKE_FADE = (0.55, 0.25)              # Anteil der Blitzfarbe eine und zwei Minuten nach dem Einschlag
COLOR_TRANSITION_MS = 450               # weicher Farbwechsel der Risikofarben zwischen den Takten (deck.gl-Transition)
SLATE = [30, 41, 59]
DEFAULT_PARTICIPATION = ht.DEFAULT_PARTICIPATION   # Anteil der Häuser mit digitalem Blitzableiter
FEED_ROWS = 6                           # so viele der jüngsten Meldungen zeigt der Eingang
PLAY_INTERVAL_S = 1.2                   # die Karte spielt das Gewitter selbst ab: eine Minute je 1,2 s, danach von vorn
SUBFRAMES = 5                           # die Karte selbst zeichnet 5 Bilder je Minute (alle 0,24 s), damit Einschläge pulsieren
FRAME_S = PLAY_INTERVAL_S / SUBFRAMES
DEFAULT_MINUTE = 15                     # Einstieg 17:45 Uhr (Gewitter bei Anna in 6 Minuten), danach Schleife über die Meldungen
LABEL_M = 12.0                          # Namensschild des Kundenhauses: so weit über dem Dach
FOCUS_ZOOM = 15.8                       # Kundenhaus vorn, das heranziehende Gewitter dahinter noch im Bild
# Kamera schaut dem Gewitter entgegen (fest, damit sie beim Abspielen nicht springt): Zugrichtung umgedreht
VIEW_BEARING = float((np.degrees(np.arctan2(*ht.STORM_VELOCITY)) + 180) % 360)
MAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"

@st.cache_data(show_spinner=False)
def _scene(participation: float) -> tuple[ht.Houses, ht.Storm]:
    """Haus-Twins und das simulierte Gewitter. Das Gewitter dient nur der Kennzahl „unerkannt“, nicht der Rechnung."""
    houses = ht.load_houses(participation)
    return houses, ht.simulate_storm(houses)


def _feed_stamp(participation: float) -> float:
    """Änderungszeit der Meldungsdatei; schreibt sie vorher, falls sie fehlt oder veraltet ist."""
    return sensor_feed.ensure(participation).stat().st_mtime


@st.cache_data(show_spinner=False, max_entries=4)
def _reports(participation: float, stamp: float) -> ht.Storm:
    """Eingang der Blitzableiter (generated_demodata/lightning_reports.csv); neu gelesen, sobald sich die Datei ändert."""
    houses, _ = _scene(participation)
    return sensor_feed.load_reports(houses)


def _loop(reports: ht.Storm) -> tuple[int, int]:
    """Abspielbereich aus der Meldungsdatei: eine ruhige Minute vor der ersten Meldung bis WINDOW_MIN Minuten nach der
    letzten, damit der letzte Einschlag ausblinkt und das Risiko abklingt, bevor die Schleife von vorn beginnt."""
    if not len(reports.t):
        return 0, ht.DURATION_MIN
    return int(np.floor(reports.t.min())), int(np.ceil(reports.t.max()) + ht.WINDOW_MIN)


@st.cache_data(show_spinner=False, max_entries=200)
def _state(participation: float, minute: int, stamp: float) -> ht.LiveState:
    houses, storm = _scene(participation)
    return ht.live_state(houses, _reports(participation, stamp), minute, truth=storm)


def _names() -> dict[str, str]:
    return {customer.id: customer.name for customer in get_customers()}


def _address(address: str) -> str:
    """Adresse aus den Gebäudedaten; fehlt sie, der Hinweis in der aktiven Sprache."""
    return t("house_address_unknown") if address == ht.UNKNOWN_ADDRESS else address


def _num(value: float) -> str:
    """Ganzzahl mit Tausendertrennzeichen der aktiven Sprache."""
    return texts.number(value, lang())


def _pct(p: float) -> str:
    return "< 1 %" if p < 0.01 else f"{p:.0%}".replace("%", " %")


def _type_label(kind: str) -> str:
    return t(f"house_type_{kind}")


def _eta_text(eta: float) -> str:
    if np.isnan(eta):
        return t("house_eta_unknown")
    return t("house_eta_now") if eta == 0 else t("house_eta_in", n=int(eta))


# ------------------------------------------------------------
# Einstieg
# ------------------------------------------------------------

def render_house_twins(customer_id: str) -> None:
    """Karte mit dem Haus-Twin daneben (wessen Haus, Gebäude, Blitzrisiko), darunter Lagebild und Risikoliste.

    Ohne Steuerpanel: das Gewitter läuft ab DEFAULT_MINUTE von selbst, dann in Schleife über den Zeitraum der
    Meldungsdatei (_loop); aktuelles Risiko als Farbe.
    """
    names = _names()
    header = st.container(key="house_header")
    participation = DEFAULT_PARTICIPATION

    houses, _ = _scene(participation)
    focus = houses.index_of_customer(customer_id)
    with header:
        if focus is None:
            # Kunde wohnt nicht in der Demo-Umgebung: eines der Erlanger Kundenhäuser in den Mittelpunkt stellen.
            st.info(t("house_not_in_area", name=names.get(customer_id, customer_id), city=ht.CITY),
                    icon=":material/info:")
            demo = sorted(c for c in houses.customer_id if c)
            picked = st.pills(t("house_demo_pick"), demo, default=demo[0], key="house_demo_customer",
                              format_func=lambda c: names.get(c, c)) or demo[0]
            focus = houses.index_of_customer(picked)
    st.session_state.setdefault("house_minute", DEFAULT_MINUTE)
    st.session_state.setdefault("house_frame", 0)
    st.session_state.setdefault("house_paused", False)
    # Nur dieser Teil läuft im Takt neu, und nur solange der Reiter offen ist. Ein einziges Fragment: mehrere mit
    # eigenem Takt verdrängen sich gegenseitig (das schnelle blieb stehen). Pausiert: gar kein Takt.
    run_every = None if st.session_state.house_paused else FRAME_S
    st.session_state.house_ticking = run_every is not None
    st.fragment(run_every=run_every)(_live)(participation, focus)

    with st.expander(t("house_how_title"), icon=":material/functions:"):
        st.markdown(t("house_how_body", window=int(ht.WINDOW_MIN), radius=int(ht.KERNEL_SIGMA_M),
                      horizon=int(ht.HORIZON_MIN), lead=int(ht.FORECAST_LEAD_MIN),
                      factor=f"{ht.PROTECTION_FACTOR:.1f}".replace(".", ","),
                      p=f"{participation * 100:.0f} %"))
    st.caption(t("house_source_note", source=houses.source))


PREVIEW_RADIUS_M = 220.0                # Vorschau im Kundendetail: nur die direkte Nachbarschaft
PREVIEW_ZOOM = 17.6
# Nachbarn deckend, aber sehr hell (wirkt blass, zeigt nur die Flächen, die die Kamera sieht); Kundenhaus kräftig blau.
NEIGHBOR_COLOR = [237, 240, 244]


def render_house_preview(customer_id: str, height: int = 300) -> bool:
    """Feste 3D-Nahansicht des Kundenhauses (ohne Gewitter, ohne Bedienung). False, wenn das Haus nicht im Modell ist."""
    participation = st.session_state.get("house_participation", 45) / 100
    houses, _ = _scene(participation)
    focus = houses.index_of_customer(customer_id)
    if focus is None:
        return False
    near = np.flatnonzero(np.hypot(houses.x - houses.x[focus], houses.y - houses.y[focus]) <= PREVIEW_RADIUS_M)
    neighbors = [{"polygon": houses.polygons[i], "height": float(houses.height_m[i])} for i in near if i != focus]
    # Blitzableiter nur auf dem Kundenhaus selbst, die Nachbarn bleiben schlichte, transparente Quader.
    rods = [{"position": [houses.lon[focus], houses.lat[focus]],
             "top": [houses.lon[focus], houses.lat[focus], houses.height_m[focus] + 4],
             "elevation": houses.height_m[focus] + 4}] if houses.has_sensor[focus] else []
    layers = [
        pdk.Layer("PolygonLayer", id="preview_houses", data=neighbors, get_polygon="polygon", extruded=True, parameters=CULL_BACK,
                  get_elevation="height", get_fill_color=NEIGHBOR_COLOR + [255],
                  material={"ambient": 0.85, "diffuse": 0.25, "shininess": 0, "specularColor": [0, 0, 0]}),
        pdk.Layer("PolygonLayer", id="preview_focus", data=[{"polygon": houses.polygons[focus],
                                                             "height": float(houses.height_m[focus]) + 0.4}],
                  get_polygon="polygon", extruded=True, parameters=CULL_BACK, get_elevation="height", get_fill_color=FOCUS_HOUSE + [255],
                  material={"ambient": 0.7, "diffuse": 0.45, "shininess": 0, "specularColor": [0, 0, 0]}),
        pdk.Layer("ColumnLayer", id="preview_rods", data=rods, get_position="position", get_elevation="elevation",
                  radius=1.2, disk_resolution=6, get_fill_color=[71, 85, 105, 255]),
        pdk.Layer("ScatterplotLayer", id="preview_rod_heads", data=rods, get_position="top",
                  get_fill_color=SENSOR_GREEN + [255], get_radius=2.2, radius_min_pixels=2),
    ]
    deck = pdk.Deck(
        layers=layers, map_style=MAP_STYLE, views=[pdk.View(type="MapView", controller=False)],
        initial_view_state=pdk.ViewState(latitude=float(houses.lat[focus]), longitude=float(houses.lon[focus]),
                                         zoom=PREVIEW_ZOOM, pitch=55, bearing=VIEW_BEARING),
    )
    st.pydeck_chart(deck, height=height, key="house_preview_map")
    return True


# ------------------------------------------------------------
# Live-Teil (läuft beim Abspielen allein im Takt neu)
# ------------------------------------------------------------

def _map_key(focus: int) -> str:
    """Kartenschlüssel mit Kundenhaus und Zähler: „Zurück“ erhöht den Zähler, das löscht die Auswahl und setzt
    die Kamera wieder auf das Kundenhaus."""
    return f"house_map_{focus}_{st.session_state.get('house_map_version', 0)}"


def _current(focus: int) -> int:
    """Das angeklickte Haus, sonst das Kundenhaus."""
    selection = st.session_state.get(_map_key(focus))
    if selection and selection.get("selection", {}).get("indices", {}).get("houses"):
        return selection["selection"]["indices"]["houses"][0]
    return focus


def _live(participation: float, focus: int) -> None:
    """Karte mit Uhr und Haus-Twin daneben, darunter das Lagebild."""
    if st.session_state.house_ticking == st.session_state.house_paused:
        st.rerun()                  # Pause/Start gedrückt: ganze Seite neu, dort wird der Takt an- oder abgeschaltet
    map_column, card_column = st.container(key="house_map_area").columns([2.1, 1], gap="medium")
    with map_column:
        _map_live(participation, focus)
    with card_column:
        _card_live(participation, focus)
    _area_live(participation)


def _map_live(participation: float, focus: int) -> None:
    """Uhr und Karte; zeichnet SUBFRAMES Bilder je Minute und zählt danach die Uhr eine Minute weiter."""
    houses, _ = _scene(participation)
    stamp = _feed_stamp(participation)
    reports = _reports(participation, stamp)
    start, end = _loop(reports)
    minute, frame = st.session_state.house_minute, st.session_state.house_frame
    if not start <= minute <= end:                      # z. B. nach neuer Meldungsdatei mit anderem Zeitraum
        minute, frame = start, 0
        st.session_state.house_minute, st.session_state.house_frame = minute, frame
    paused = st.session_state.house_paused
    if paused:
        pass                                            # Uhr steht; Klicks auf die Karte zählen nicht weiter
    elif frame + 1 >= SUBFRAMES:
        st.session_state.house_frame = 0
        st.session_state.house_minute = minute + 1 if minute < end else start
    else:
        st.session_state.house_frame = frame + 1
    _clock_bar(minute, start, end, paused)
    state = _state(participation, minute, stamp)
    # Karte füllt die Spalte bis zur Unterkante des Haus-Twins daneben (Mindesthöhe per CSS)
    with st.container(height="stretch", key="house_map_box"):
        st.pydeck_chart(
            _deck(houses, reports, state, frame, _current(focus), focus, _names()),
            on_select="rerun", selection_mode="single-object", key=_map_key(focus), height="stretch",
            alt=t("house_map_alt", city=ht.CITY),
        )
    _legend()


def _clock_bar(minute: int, start: int, end: int, paused: bool) -> None:
    """Uhrzeit, Fortschritt im Demo-Zeitablauf und Pause/Start in einem Kasten über der Karte."""
    with st.container(border=True, horizontal=True, vertical_alignment="center", gap="medium", key="house_clock_bar"):
        # feste Breite: sonst verschiebt jede neue Uhrzeit den Fortschrittsbalken daneben
        st.markdown(f"#### :material/schedule: {t('house_clock', time=ht.clock(minute))}", width=150)
        with st.container(gap="small", key="house_clock_progress"):
            st.caption(t("house_demo_time", start=ht.clock(start), end=ht.clock(end)))
            st.progress((minute - start) / max(end - start, 1))
        st.button(t("house_play") if paused else t("house_pause"),
                  icon=":material/play_arrow:" if paused else ":material/pause:", key="house_play_pause",
                  on_click=_toggle_pause)


def _toggle_pause() -> None:
    """Callback statt Rückgabewert: geht nicht verloren, auch wenn der Takt des Fragments gleichzeitig neu startet."""
    st.session_state.house_paused = not st.session_state.house_paused


def _card_live(participation: float, focus: int) -> None:
    """Haus-Twin des Kunden oder des angeklickten Hauses, im Minutentakt."""
    houses, _ = _scene(participation)
    state = _state(participation, st.session_state.house_minute, _feed_stamp(participation))
    _house_card(houses, state, _current(focus), focus, _names())


def _area_live(participation: float) -> None:
    """Lagebild des Gebiets: Kennzahlen, Eingang der Blitzableiter, Häuser mit dem höchsten Risiko."""
    houses, _ = _scene(participation)
    stamp = _feed_stamp(participation)
    minute = st.session_state.house_minute
    state, names = _state(participation, minute, stamp), _names()
    st.markdown(f"**:material/thunderstorm: {t('house_area_title', city=ht.CITY)}**")
    _metrics(houses, state, participation)
    _feed(houses, _reports(participation, stamp), minute, names)
    _risk_table(houses, state, names)


def _metrics(houses: ht.Houses, state: ht.LiveState, participation: float) -> None:
    sensors, at_risk_now = int(houses.has_sensor.sum()), int((state.p_now >= 0.05).sum())
    with st.container(horizontal=True, key="house_metrics"):
        st.metric(t("house_kpi_sensors"), _num(sensors),
                  t("house_kpi_sensors_note", n=len(houses), p=f"{participation * 100:.0f} %"), delta_color="off",
                  border=True)
        st.metric(t("house_kpi_reports"), len(state.reported), t("house_kpi_reports_note", n=len(state.unseen)),
                  delta_color="off", border=True)
        st.metric(t("house_kpi_risk"), at_risk_now,
                  t("house_kpi_risk_note", n=int((state.p_forecast >= 0.05).sum())), delta_color="off", border=True)


# ------------------------------------------------------------
# Karte
# ------------------------------------------------------------

def _mix(base: list[int], share: float) -> list[int]:
    """Risikofarbe mit dem Anteil share der Einschlagsfarbe überblendet."""
    return [round(b + (f - b) * share) for b, f in zip(base, STRIKE_COLOR)]


def _strike_colors(houses: ht.Houses, reports: ht.Storm, minute: int, frame: int,
                   base: list[list[int]]) -> dict[int, list[int]]:
    """Farbe je getroffenem Haus: in der Minute des Einschlags abwechselnd Gelb und Weiß, danach verblassend."""
    colors: dict[int, list[int]] = {}
    for age, share in reversed(list(enumerate(STRIKE_FADE, start=1))):          # ältere zuerst, frischere überschreiben
        for i in reports.hit[(reports.t <= minute - age) & (reports.t > minute - age - 1)]:
            colors[int(i)] = _mix(base[i], share)
    pulse = STRIKE_COLOR if frame % 2 == 0 else STRIKE_WHITE
    for i in reports.hit[(reports.t <= minute) & (reports.t > minute - 1)]:
        colors[int(i)] = pulse
    return colors


def _deck(houses, reports, state, frame, current, focus, names) -> pdk.Deck:
    """Ruhige Karte: Häuser in Risikofarbe, gemeldete Einschläge als Aufblitzen des Hauses, Kundenhaus blau."""
    levels = [ht.level(p) for p in state.p_now]
    table = pd.DataFrame({
        "polygon": houses.polygons,
        "height": houses.height_m,
        "color": [LEVEL_COLORS[lv] + [255] for lv in levels],
        "title": [f"{names.get(c, c)} · {_address(a)}" if c else _address(a)
                  for c, a in zip(houses.customer_id, houses.address)],
        "kind": [_type_label(k) for k in houses.building_type],
        "dims": [f"{length:.0f} × {width:.0f} × {height:.0f} m" for length, width, height
                 in zip(houses.length_m, houses.width_m, houses.height_m)],
        "sensor": [t("house_yes") if s else t("house_no") for s in houses.has_sensor],
        "now": [_pct(p) for p in state.p_now],
        "forecast": [_pct(p) for p in state.p_forecast],
    })
    layers = [pdk.Layer(
        "PolygonLayer", id="houses", data=table, get_polygon="polygon", extruded=True, parameters=CULL_BACK, get_elevation="height",
        get_fill_color="color", pickable=True, auto_highlight=True, highlight_color=ALLIANZ_BLUE + [140],
        transitions={"getFillColor": COLOR_TRANSITION_MS},
    )]

    # Kundenhaus blau, angeklicktes anderes Haus dunkel
    layers.append(pdk.Layer(
        "PolygonLayer", id="focus", data=[{"polygon": houses.polygons[focus], "height": float(houses.height_m[focus]) + 0.4}],
        get_polygon="polygon", extruded=True, parameters=CULL_BACK, get_elevation="height", get_fill_color=FOCUS_HOUSE + [255],
    ))
    if current != focus:
        layers.append(pdk.Layer(
            "PolygonLayer", id="current", data=[{"polygon": houses.polygons[current],
                                                 "height": float(houses.height_m[current]) + 0.4}],
            get_polygon="polygon", extruded=True, parameters=CULL_BACK, get_elevation="height", get_fill_color=SLATE + [255],
        ))

    # Einschläge: getroffene Häuser als eigene, unbeleuchtete Hülle darüber, damit sie wirklich hell aufleuchten
    # (die Schattierung der Häuser würde das Gelb sonst matt machen): erst Pulsieren, dann Verblassen zur Hausfarbe.
    base = [FOCUS_HOUSE if i == focus else LEVEL_COLORS[lv] for i, lv in enumerate(levels)]
    strikes = [{"polygon": houses.polygons[i], "height": float(houses.height_m[i]) + 0.6, "color": color + [255]}
               for i, color in _strike_colors(houses, reports, state.minute, frame, base).items()]
    layers.append(pdk.Layer(
        "PolygonLayer", id="strikes", data=strikes, get_polygon="polygon", extruded=True, parameters=CULL_BACK, get_elevation="height",
        get_fill_color="color", material={"ambient": 1.0, "diffuse": 0.0, "shininess": 0, "specularColor": [0, 0, 0]},
    ))

    # Namensschild über dem Kundenhaus
    # Konstante Strings als pdk.types.String, sonst wertet pydeck sie als Ausdruck aus ("@@=auto").
    font, charset = pdk.types.String("Source Sans Pro, sans-serif"), pdk.types.String("auto")
    layers.append(pdk.Layer(
        "TextLayer", id="focus_label",
        data=[{"position": [houses.lon[focus], houses.lat[focus], float(houses.height_m[focus]) + LABEL_M],
               "text": names.get(houses.customer_id[focus], houses.customer_id[focus])}],
        get_position="position", get_text="text", get_size=16, get_color=[255, 255, 255],
        background=True, get_background_color=ALLIANZ_BLUE + [255], background_padding=[8, 4],
        get_text_anchor=pdk.types.String("middle"), get_alignment_baseline=pdk.types.String("bottom"), billboard=True,
        character_set=charset, font_family=font, font_weight=700,
    ))

    return pdk.Deck(
        layers=layers, map_style=MAP_STYLE,
        initial_view_state=pdk.ViewState(latitude=float(houses.lat[focus]), longitude=float(houses.lon[focus]),
                                         zoom=FOCUS_ZOOM, pitch=55, bearing=VIEW_BEARING),
        tooltip={"html": "<b>{title}</b><br/>{kind} · {dims}<br/>" + t("house_tooltip"),
                 "style": {"fontSize": "12px"}},
    )


def _legend() -> None:
    """Eine Zeile unter der Karte: Einschlag, Risikoskala, Kundenhaus."""
    def swatch(rgb: list[int]) -> str:
        return (f'<span style="display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-1px;'
                f'background:rgb({rgb[0]},{rgb[1]},{rgb[2]});border:1px solid rgba(15,23,42,.25)"></span>')
    scale = "".join(swatch(c) for c in LEVEL_COLORS)
    st.html(
        f'<div style="display:flex;flex-wrap:wrap;gap:0.4rem 1.4rem;font-size:0.8rem;color:#475569">'
        f'<span>{swatch(STRIKE_COLOR)} {t("house_legend_strike")}</span>'
        f'<span>{scale} {t("house_legend_risk")}</span>'
        f'<span>{swatch(FOCUS_HOUSE)} {t("house_legend_customer")}</span></div>'
    )


# ------------------------------------------------------------
# Haus-Twin und Risikoliste
# ------------------------------------------------------------

def _house_card(houses: ht.Houses, state: ht.LiveState, i: int, focus: int, names: dict[str, str]) -> None:
    """Haus-Twin neben der Karte: wessen Haus, Gebäudedaten, dann das Blitzrisiko als ein Teil des Twins."""
    customer = houses.customer_id[i]
    focus_name = names.get(houses.customer_id[focus], houses.customer_id[focus])
    with st.container(border=True, key="house_card"):
        if i == focus:
            st.markdown(f"#### :material/home_pin: {t('house_card_customer', name=focus_name)}")
            st.caption(f"{_address(houses.address[i])}, {ht.CITY} · {t('house_card_hint')}")
        else:
            st.markdown(f"#### :material/home: {_address(houses.address[i])}")
            st.caption(t("house_card_other_customer", name=names.get(customer, customer)) if customer
                       else t("house_card_neighbor"))
            st.button(t("house_back", name=focus_name), icon=":material/undo:", key="house_back",
                      on_click=_back_to_focus, width="stretch")
        badges = t("house_header_sensor_yes") if houses.has_sensor[i] else t("house_header_sensor_no")
        if i == focus:
            badges += f" {t('house_header_map')}"
        st.markdown(badges)

        st.markdown(f"**{t('house_card_building')}**")
        rows = [
            (t("house_fact_type"), f"{_type_label(houses.building_type[i])}, {houses.floors[i]} {t('house_floors')}"),
            (t("house_fact_dims"), f"{houses.length_m[i]:.0f} × {houses.width_m[i]:.0f} × {houses.height_m[i]:.0f} m"),
            (t("house_fact_year"), str(houses.year[i]) if houses.year[i] else t("house_unknown")),
            (t("house_fact_footprint"), f"{_num(houses.footprint_m2[i])} m²"),
            (t("house_fact_collection"), f"{_num(houses.collection_area_m2[i])} m²"),
            (t("house_fact_source"), t("house_source_customer") if customer else t("house_source_osm")),
        ]
        st.table(pd.DataFrame(rows, columns=[t("house_fact"), t("house_value")]).set_index(t("house_fact")))

        st.markdown(f"**:material/thunderstorm: {t('house_card_live')}**")
        # 2 × 2: Risiko jetzt und Prognose, Ankunft und Schaden
        top_left, top_right = st.columns(2, gap="small")
        top_left.metric(t("house_risk_now"), _pct(state.p_now[i]), border=True)
        top_right.metric(t("house_risk_forecast"), _pct(state.p_forecast[i]), border=True)
        bottom_left, bottom_right = st.columns(2, gap="small")
        bottom_left.metric(t("house_eta"), _eta_text(state.eta_min[i]), border=True)
        bottom_right.metric(t("house_damage"), t("eur_amount", amount=_num(state.expected_damage_eur[i])), border=True)
        st.caption(t("house_evidence", sensors=int(state.nearby_sensors[i]), reports=int(state.nearby_reports[i]),
                     radius=int(ht.KERNEL_SIGMA_M), window=int(ht.WINDOW_MIN)))
        if houses.has_sensor[i]:
            st.success(t("house_rec_sensor"), icon=":material/verified_user:")
        else:
            neighbors = int((np.hypot(houses.x - houses.x[i], houses.y - houses.y[i]) <= ht.KERNEL_SIGMA_M).sum() - 1)
            st.warning(t("house_rec_no_sensor", n=neighbors,
                         p=f"{1 - ht.PROTECTION_FACTOR:.0%}".replace("%", " %")), icon=":material/bolt:")
        if customer:
            # immer da, unter 5 % nur ausgegraut: sonst ändert der Kasten im Takt seine Höhe und die Karte springt mit
            st.button(t("house_warn_one"), icon=":material/notifications_active:", key="house_warn_one",
                      width="stretch", on_click=_toast, disabled=bool(state.p_now[i] < 0.05),
                      help=t("house_warn_one_help"),
                      args=(t("house_warn_one_done", name=names.get(customer, customer)),))


def _back_to_focus() -> None:
    """Neuer Kartenschlüssel: Auswahl weg, Kamera zurück aufs Kundenhaus."""
    st.session_state.house_map_version = st.session_state.get("house_map_version", 0) + 1


def _feed(houses: ht.Houses, reports: ht.Storm, minute: int, names: dict[str, str]) -> None:
    """Die jüngsten eingegangenen Meldungen der Blitzableiter, so wie sie in der Meldungsdatei stehen."""
    arrived = np.flatnonzero(reports.t <= minute)[::-1][:FEED_ROWS]
    with st.container(border=True, key="house_feed"):
        st.markdown(f"**:material/sensors: {t('house_feed_title')}**")
        if not len(arrived):
            st.caption(t("house_feed_empty"))
        for k in arrived:
            i = int(reports.hit[k])
            customer = houses.customer_id[i]
            who = names.get(customer, customer) if customer else t("house_feed_customer")   # Kunde ohne Detailprofil
            where = f"{who} · {_address(houses.address[i])}"
            st.markdown(t("house_feed_item", time=ht.clock(reports.t[k]), sensor=f"LA-{houses.ids[i]}", where=where,
                          ka=f"{reports.current_ka[k]:.0f}"))
        st.caption(t("house_feed_note", file=sensor_feed.REPORTS_FILE.name))


def _risk_table(houses: ht.Houses, state: ht.LiveState, names: dict[str, str]) -> None:
    top = np.argsort(-state.p_now)[:10]
    top = top[state.p_now[top] >= 0.01]
    head, action = st.columns([3, 1.4], vertical_alignment="bottom")
    head.markdown(f"**{t('house_table_title')}**")
    at_risk = int((state.p_now >= 0.05).sum())
    action.button(t("house_warn_all", n=at_risk), icon=":material/campaign:", key="house_warn_all",
                  disabled=at_risk == 0, width="stretch",
                  on_click=_toast, args=(t("house_warn_all_done", n=at_risk),))
    if len(top) == 0:
        st.caption(t("house_table_empty"))
        return
    frame = pd.DataFrame({
        t("house_col_address"): [_address(houses.address[i]) for i in top],
        t("house_col_customer"): [names.get(houses.customer_id[i], "") for i in top],
        t("house_col_type"): [_type_label(houses.building_type[i]) for i in top],
        t("house_col_height"): [round(float(houses.height_m[i])) for i in top],
        t("house_col_sensor"): [bool(houses.has_sensor[i]) for i in top],
        t("house_col_now"): [float(state.p_now[i]) for i in top],
        t("house_col_forecast"): [float(state.p_forecast[i]) for i in top],
        t("house_col_eta"): [_eta_text(state.eta_min[i]) for i in top],
    })
    st.dataframe(
        frame, hide_index=True, width="stretch",
        column_config={
            t("house_col_height"): st.column_config.NumberColumn(format="%d m"),
            t("house_col_now"): st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
            t("house_col_forecast"): st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
        },
        alt=t("house_table_alt"),
    )


def _toast(message: str) -> None:
    """Demo-Aktion: keine echte Benachrichtigung, nur Bestätigung."""
    st.toast(message, icon=":material/notifications_active:")
