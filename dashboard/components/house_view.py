"""
Reiter „Haus-Twins 3D“ im Digital Twin: echte Gebäude in Erlangen als 3D-Quader, digitale Blitzableiter
und ein Live-Lagebild eines simulierten Gewitters. Die Rechenlogik steht in ../house_twins.py.

Ablauf: Oben steht, wessen Haus wir ansehen (der Kunde aus dem Dashboard). Links unter der Kundenliste steht das
Steuerpanel mit Uhr, Abspielknöpfen, Ansicht, Legende und Einstellungen. Das Lagebild der gewählten Minute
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
from i18n import current_language, t

sys.path.append(str(Path(__file__).resolve().parents[2]))
import house_twins as ht  # noqa: E402

# Farben je Risikostufe (niedrig, erhöht, hoch, sehr hoch); Stufe steht zusätzlich im Tooltip und in der Tabelle.
LEVEL_COLORS = [[203, 213, 225], [250, 204, 21], [249, 115, 22], [220, 38, 38]]
ALLIANZ_BLUE = [0, 55, 129]
# Jede Bedeutung hat eine eigene Farbe: Blau nur für das Kundenhaus, Grün für Blitzableiter, Violett für das Gewitter.
SENSOR_GREEN = [22, 163, 74]
STORM_VIOLET = [124, 58, 237]
FLASH_YELLOW = [255, 236, 110]
SLATE = [30, 41, 59]
PLAY_INTERVAL_S = 1.2
DEFAULT_MINUTE = 17                     # 17:47 Uhr: erste Meldungen auf der Zugbahn, Gewitter auf dem Weg zum Kundenhaus
RISK_BLOCK_M_PER_PCT = 2.0              # Höhenmodus: 2 m Aufsatz je Prozentpunkt Risiko (10 m = 5 %)
BEACON_M = 32.0                         # Markierung des Kundenhauses: Linie vom Dach bis zum Namensschild
FOCUS_ZOOM = 15.8                       # Kundenhaus vorn, das heranziehende Gewitter dahinter noch im Bild
# Kamera schaut dem Gewitter entgegen (fest, damit sie beim Abspielen nicht springt): Zugrichtung umgedreht
VIEW_BEARING = float((np.degrees(np.arctan2(*ht.STORM_VELOCITY)) + 180) % 360)
# Gewitter-Ebenen über allem zeichnen: sonst verschwinden Kreise, Pfeil und Beschriftung hinter den Gebäuden
ON_TOP = {"depthCompare": "always", "depthWriteEnabled": False}
MAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"
# Steuerpanel (links unter der Kundenliste) erst zeigen, wenn die Karte die obere Bildschirmhälfte erreicht: dann
# schwebt es auf Höhe der Kartenoberkante über der linken Spalte und bleibt oben (1rem) stehen. Nur ab 901 px Breite,
# darunter steht es normal unter der Liste. Die Darstellung steht in styles/dashboard.css (html[data-house-panel]).
PANEL_SCRIPT = """<script>
(() => {
  if (window.c360HousePanel) { window.c360HousePanel(); return; }
  const root = document.documentElement, margin = 16;
  let queued = false;
  const update = () => {
    queued = false;
    const panel = document.querySelector('.st-key-house_panel');
    const map = document.querySelector('.st-key-house_map_area');
    const list = document.querySelector('.st-key-panel_list');
    if (!panel || !map || !list || !window.matchMedia('(min-width: 901px)').matches) {
      delete root.dataset.housePanel;
      return;
    }
    const column = list.getBoundingClientRect(), mapTop = map.getBoundingClientRect().top;
    root.style.setProperty('--house-panel-left', column.left + 'px');
    root.style.setProperty('--house-panel-width', column.width + 'px');
    root.style.setProperty('--house-panel-top', Math.max(margin, mapTop) + 'px');
    root.dataset.housePanel = mapTop <= window.innerHeight * 0.5 ? 'shown' : 'hidden';
  };
  const schedule = () => { if (!queued) { queued = true; requestAnimationFrame(update); } };
  window.c360HousePanel = schedule;
  document.addEventListener('scroll', schedule, { capture: true, passive: true });
  window.addEventListener('resize', schedule);
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  schedule();
})();
</script>"""
HEADINGS_EN = {"Norden": "north", "Nordosten": "north-east", "Osten": "east", "Südosten": "south-east",
               "Süden": "south", "Südwesten": "south-west", "Westen": "west", "Nordwesten": "north-west"}


@st.cache_data(show_spinner=False)
def _scene(participation: float) -> tuple[ht.Houses, ht.Storm]:
    houses = ht.load_houses(participation)
    return houses, ht.simulate_storm(houses)


@st.cache_data(show_spinner=False, max_entries=200)
def _state(participation: float, minute: int) -> ht.LiveState:
    houses, storm = _scene(participation)
    return ht.live_state(houses, storm, minute)


def _names() -> dict[str, str]:
    return {customer.id: customer.name for customer in get_customers()}


def _pct(p: float) -> str:
    return "< 1 %" if p < 0.01 else f"{p:.0%}".replace("%", " %")


def _type_label(kind: str) -> str:
    return t(f"house_type_{kind}")


def _eta_text(eta: float) -> str:
    if np.isnan(eta):
        return t("house_eta_unknown")
    return t("house_eta_now") if eta == 0 else t("house_eta_in", n=int(eta))


def _heading_text(velocity) -> str:
    if not velocity:
        return t("house_track_unknown")
    direction = ht.heading(velocity)
    direction = HEADINGS_EN[direction] if current_language() == "en" else direction
    return t("house_track_value", direction=direction, speed=f"{np.hypot(*velocity) * 0.06:.0f}")


# ------------------------------------------------------------
# Einstieg
# ------------------------------------------------------------

def render_house_twins(customer_id: str, side=None) -> None:
    """Kopfzeile (wessen Haus), Live-Karte mit Haus-Twin daneben, Lagebild und Risikoliste.

    side: Container unter der Kundenliste. Dort steht das Steuerpanel (Zeit, Ansicht, Legende, Einstellungen);
    ohne side steht es über der Karte.
    """
    st.session_state.setdefault("house_minute", DEFAULT_MINUTE)
    st.session_state.setdefault("house_playing", False)
    names = _names()
    header = st.container(key="house_header")   # wird nach dem Panel befüllt, steht aber oben

    panel = (side if side is not None else st).container(border=True, key="house_panel")
    with panel:
        st.markdown(f"**:material/tune: {t('house_panel_title')}**")
        time_slot = st.container(key="house_time_slot")   # Uhr und Zeitschieber: läuft im Live-Teil mit
        playing = _player()
        mode = st.segmented_control(t("house_color_by"), ["now", "forecast"], default="now",
                                    format_func=lambda m: t(f"house_mode_{m}_short"), key="house_mode") or "now"
        display = st.segmented_control(t("house_display"), ["color", "height"], default="color",
                                       format_func=lambda d: t(f"house_display_{d}"), key="house_display") or "color"
        legend_slot = st.container(key="house_legend_slot")
        # Zusatzebenen und Simulation: standardmäßig zu, damit das Kundenhaus im Fokus bleibt
        with st.expander(t("house_settings"), icon=":material/settings:"):
            extras = {
                "unseen": st.toggle(t("house_show_unseen"), key="house_unseen", help=t("house_show_unseen_help")),
                "all_rods": st.toggle(t("house_all_rods"), key="house_all_rods",
                                      help=t("house_all_rods_help", radius=int(ht.KERNEL_SIGMA_M))),
                "other_labels": st.toggle(t("house_other_labels"), key="house_other_labels"),
            }
            participation = st.slider(t("house_participation"), 10, 100, 45, step=5, format="%d %%",
                                      key="house_participation", help=t("house_participation_help")) / 100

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
        _header(houses, focus, names)
    with legend_slot:
        _legend(names.get(houses.customer_id[focus], ""), mode, display, extras)

    if side is not None:
        with st.container(key="house_panel_script"):
            st.html(PANEL_SCRIPT, unsafe_allow_javascript=True)

    live = st.fragment(run_every=PLAY_INTERVAL_S if playing else None)(_live)
    live(participation, mode, display, extras, focus, playing, time_slot)

    with st.expander(t("house_how_title"), icon=":material/functions:"):
        st.markdown(t("house_how_body", window=int(ht.WINDOW_MIN), radius=int(ht.KERNEL_SIGMA_M),
                      horizon=int(ht.HORIZON_MIN), lead=int(ht.FORECAST_LEAD_MIN),
                      factor=f"{ht.PROTECTION_FACTOR:.1f}".replace(".", ",")))
    st.caption(t("house_source_note", source=houses.source))


def _player() -> bool:
    """Abspielknopf über die volle Breite, darunter eine Minute zurück, Demo-Start, eine Minute vor."""
    playing = st.session_state.house_playing
    st.button(t("house_pause") if playing else t("house_play"), type="primary", key="house_play_button",
              icon=":material/pause:" if playing else ":material/play_arrow:", on_click=_toggle_play, width="stretch")
    # Pfeile als reine Symbolknöpfe (Name per Tooltip), damit alles auch im schmalen Panel lesbar bleibt
    back, restart, forward = st.columns([1, 1.7, 1], gap="xsmall")
    back.button("", icon=":material/chevron_left:", key="house_prev", on_click=_step, args=(-1,),
                help=t("house_prev_help"), width="stretch")
    restart.button(ht.clock(DEFAULT_MINUTE), icon=":material/replay:", key="house_restart", on_click=_jump,
                   args=(DEFAULT_MINUTE,), help=t("house_restart_help", time=ht.clock(DEFAULT_MINUTE)), width="stretch")
    forward.button("", icon=":material/chevron_right:", key="house_next", on_click=_step, args=(1,),
                   help=t("house_next_help"), width="stretch")
    return playing


def _toggle_play() -> None:
    st.session_state.house_playing = not st.session_state.house_playing


def _step(delta: int) -> None:
    st.session_state.house_playing = False
    st.session_state.house_minute = int(np.clip(st.session_state.house_minute + delta, 0, ht.DURATION_MIN))


def _jump(minute: int) -> None:
    st.session_state.house_playing = False
    st.session_state.house_minute = minute


def _header(houses: ht.Houses, i: int, names: dict[str, str]) -> None:
    """Wessen Haus wir ansehen: knüpft an das Kundenprofil im Dashboard an."""
    customer = houses.customer_id[i]
    with st.container(border=True, key="house_header_card"):
        st.markdown(f"#### :material/home_pin: {t('house_header_title', name=names.get(customer, customer))}")
        st.markdown(t("house_header_facts", address=houses.address[i], city=ht.CITY,
                      kind=_type_label(houses.building_type[i]), floors=int(houses.floors[i]),
                      length=f"{houses.length_m[i]:.0f}", width=f"{houses.width_m[i]:.0f}",
                      height=f"{houses.height_m[i]:.0f}", year=houses.year[i] or t("house_unknown")))
        sensor = t("house_header_sensor_yes") if houses.has_sensor[i] else t("house_header_sensor_no")
        st.markdown(f"{sensor} {t('house_header_map')}")


# ------------------------------------------------------------
# Live-Teil (läuft beim Abspielen allein im Takt neu)
# ------------------------------------------------------------

def _live(participation: float, mode: str, display: str, extras: dict[str, bool], focus: int, playing: bool,
          time_slot) -> None:
    houses, storm = _scene(participation)
    if playing:
        st.session_state.house_minute = (st.session_state.house_minute + 1) % (ht.DURATION_MIN + 1)
    # Uhr und Zeitschieber stehen im Steuerpanel, laufen aber mit der Karte im Takt neu.
    with time_slot:
        st.markdown(f"#### :material/schedule: {t('house_clock', time=ht.clock(st.session_state.house_minute))}")
        minute = st.select_slider(t("house_time"), options=list(range(ht.DURATION_MIN + 1)), key="house_minute",
                                  format_func=lambda m: t("house_clock", time=ht.clock(m)),
                                  label_visibility="collapsed")
    state = _state(participation, minute)
    risk = state.p_forecast if mode == "forecast" else state.p_now
    names = _names()

    # Der Kartenschlüssel enthält Kundenhaus und Zähler: „Zurück“ erhöht den Zähler, das löscht die Auswahl
    # und setzt die Kamera wieder auf das Kundenhaus.
    map_key = f"house_map_{focus}_{st.session_state.get('house_map_version', 0)}"
    selection = st.session_state.get(map_key)
    picked = None
    if selection and selection.get("selection", {}).get("indices", {}).get("houses"):
        picked = selection["selection"]["indices"]["houses"][0]
    current = picked if picked is not None else focus

    # Schlüssel house_map_area: daran richtet das Skript das Steuerpanel aus
    map_column, card_column = st.container(key="house_map_area").columns([2.1, 1], gap="medium")
    with map_column:
        st.pydeck_chart(
            _deck(houses, storm, state, risk, display, extras, current, focus, names),
            on_select="rerun", selection_mode="single-object", key=map_key, height=720,
            alt=t("house_map_alt", city=ht.CITY),
        )
    with card_column:
        _house_card(houses, state, current, focus, names)

    st.markdown(f"**:material/thunderstorm: {t('house_area_title', city=ht.CITY)}**")
    _metrics(houses, state, participation)
    _risk_table(houses, state, names)


def _legend(name: str, mode: str, display: str, extras: dict[str, bool]) -> None:
    """Legende im Steuerpanel: eine kurze Zeile je Symbol, Farben wie auf der Karte."""
    scope = t("house_legend_rods_all") if extras["all_rods"] else \
        t("house_legend_rods_near", radius=int(ht.KERNEL_SIGMA_M))
    lines = [t("house_legend_risk", what=t(f"house_mode_{mode}"))]
    if display == "height":
        lines.append(t("house_legend_height"))
    lines += [
        t("house_legend_house", name=name),
        t("house_legend_selected"),
        t("house_legend_rods", scope=scope),
        t("house_legend_reports"),
        t("house_legend_storm", lead=int(ht.FORECAST_LEAD_MIN)),
    ]
    st.markdown(f"**:material/info: {t('house_legend_title')}**")
    with st.container(gap="small", key="house_legend"):
        for line in lines:
            st.markdown(f":small[{line}]")   # nicht als caption: die Farben der Symbole sollen kräftig bleiben


def _metrics(houses: ht.Houses, state: ht.LiveState, participation: float) -> None:
    sensors, at_risk_now = int(houses.has_sensor.sum()), int((state.p_now >= 0.05).sum())
    with st.container(horizontal=True, key="house_metrics"):
        st.metric(t("house_kpi_sensors"), f"{sensors:,}".replace(",", "."),
                  t("house_kpi_sensors_note", n=len(houses), p=f"{participation * 100:.0f} %"), delta_color="off",
                  border=True)
        st.metric(t("house_kpi_reports"), len(state.reported), t("house_kpi_reports_note", n=len(state.unseen)),
                  delta_color="off", border=True)
        st.metric(t("house_kpi_risk"), at_risk_now,
                  t("house_kpi_risk_note", n=int((state.p_forecast >= 0.05).sum())), delta_color="off", border=True)
        st.metric(t("house_kpi_track"), _heading_text(state.velocity), t("house_kpi_track_note"), delta_color="off",
                  border=True)


# ------------------------------------------------------------
# Karte
# ------------------------------------------------------------

def _zigzag(lon: float, lat: float, ground: float, seed: int) -> list[list[float]]:
    """Blitz als Zickzack-Linie aus 450 m Höhe bis aufs Dach bzw. den Boden."""
    rng = np.random.default_rng(seed)
    z = np.linspace(450, ground, 7)
    jitter = rng.normal(0, 0.00012, (7, 2))
    jitter[-1] = 0
    return [[lon + dx, lat + dy, float(h)] for (dx, dy), h in zip(jitter, z)]


def _deck(houses, storm, state, risk, display, extras, current, focus, names) -> pdk.Deck:
    show_unseen = extras["unseen"]
    levels = [ht.level(p) for p in risk]
    frame = pd.DataFrame({
        "polygon": houses.polygons,
        "height": houses.height_m,
        "color": [LEVEL_COLORS[lv] + [235] for lv in levels],
        "title": [f"{names.get(c, c)} · {a}" if c else a for c, a in zip(houses.customer_id, houses.address)],
        "kind": [_type_label(k) for k in houses.building_type],
        "dims": [f"{length:.0f} × {width:.0f} × {height:.0f} m" for length, width, height
                 in zip(houses.length_m, houses.width_m, houses.height_m)],
        "sensor": [t("house_yes") if s else t("house_no") for s in houses.has_sensor],
        "now": [_pct(p) for p in state.p_now],
        "forecast": [_pct(p) for p in state.p_forecast],
    })
    layers = [pdk.Layer(
        "PolygonLayer", id="houses", data=frame, get_polygon="polygon", extruded=True, get_elevation="height",
        get_fill_color="color", pickable=True, auto_highlight=True, highlight_color=ALLIANZ_BLUE + [140],
    )]

    # Höhenmodus: Aufsatz mit dem Grundriss des Hauses auf dem Dach (z = Dachhöhe), Höhe proportional zum Risiko.
    # Das Haus selbst behält seine echte Höhe.
    block = np.where(risk >= 0.01, risk * 100 * RISK_BLOCK_M_PER_PCT, 0.0) if display == "height" else np.zeros(len(houses))
    if display == "height":
        blocks = [{"polygon": [[lon, lat, float(houses.height_m[i])] for lon, lat in houses.polygons[i]],
                   "elevation": float(block[i]), "color": LEVEL_COLORS[levels[i]] + [190]}
                  for i in np.flatnonzero(block > 0)]
        layers.append(pdk.Layer("PolygonLayer", id="risk_blocks", data=blocks, get_polygon="polygon", extruded=True,
                                get_elevation="elevation", get_fill_color="color", wireframe=True,
                                get_line_color=[255, 255, 255, 120]))

    # Kundenhaus aus dem Dashboard: blau, Ring am Boden, Linie bis zum Namensschild
    focus_top = float(houses.height_m[focus] + block[focus])
    layers += [
        pdk.Layer("PolygonLayer", id="focus", data=[{"polygon": houses.polygons[focus],
                                                     "height": float(houses.height_m[focus]) + 0.4}],
                  get_polygon="polygon", extruded=True, get_elevation="height", get_fill_color=ALLIANZ_BLUE + [240]),
        pdk.Layer("ScatterplotLayer", id="focus_ring",
                  data=[{"position": [houses.lon[focus], houses.lat[focus]],
                         "radius": float(np.hypot(houses.length_m[focus], houses.width_m[focus]) * 0.6 + 8)}],
                  get_position="position", get_radius="radius", stroked=True, filled=True,
                  get_fill_color=ALLIANZ_BLUE + [40], get_line_color=ALLIANZ_BLUE + [255], line_width_min_pixels=3),
        pdk.Layer("PathLayer", id="focus_beacon",
                  data=[{"path": [[houses.lon[focus], houses.lat[focus], focus_top],
                                  [houses.lon[focus], houses.lat[focus], focus_top + BEACON_M]]}],
                  get_path="path", get_color=ALLIANZ_BLUE + [255], width_min_pixels=3, get_width=1.5),
    ]
    # Angeklicktes anderes Haus: dunkel
    if current != focus:
        layers.append(pdk.Layer(
            "PolygonLayer", id="current", data=[{"polygon": houses.polygons[current],
                                                 "height": float(houses.height_m[current]) + 0.4}],
            get_polygon="polygon", extruded=True, get_elevation="height", get_fill_color=SLATE + [235],
        ))

    # Digitale Blitzableiter: Stab auf dem Dach, Kopf blau, gelb nach gemeldetem Einschlag.
    # Standard: nur die Nachbarschaft des gezeigten Hauses (genau die Sensoren, die in seinem Twin als Belege zählen).
    hit_houses = set(storm.hit[state.reported].tolist())
    near = np.hypot(houses.x - houses.x[current], houses.y - houses.y[current]) <= ht.KERNEL_SIGMA_M
    sensors = np.flatnonzero(houses.has_sensor & (near | extras["all_rods"]))
    rods = [{"position": [houses.lon[i], houses.lat[i]], "top": [houses.lon[i], houses.lat[i], houses.height_m[i] + 4],
             "elevation": houses.height_m[i] + 4,
             "color": FLASH_YELLOW + [255] if i in hit_houses else SENSOR_GREEN + [255]} for i in sensors]
    layers += [
        pdk.Layer("ColumnLayer", id="rods", data=rods, get_position="position", get_elevation="elevation",
                  radius=1.2, disk_resolution=6, get_fill_color=[71, 85, 105, 255]),
        pdk.Layer("ScatterplotLayer", id="rod_heads", data=rods, get_position="top", get_fill_color="color",
                  get_radius=2.2, radius_min_pixels=2),
    ]

    # Gemeldete Einschläge im Fenster (auf dem Dach), ältere blasser
    reports = [{"position": [storm.lon[k], storm.lat[k], houses.height_m[storm.hit[k]] + 1],
                "color": FLASH_YELLOW + [int(255 - 30 * (state.minute - storm.t[k]))]} for k in state.reported]
    layers.append(pdk.Layer("ScatterplotLayer", id="reports", data=reports, get_position="position",
                            get_fill_color="color", get_line_color=[255, 255, 255], stroked=True, get_radius=14,
                            line_width_min_pixels=1))
    if show_unseen:
        unseen = [{"position": [storm.lon[k], storm.lat[k]]} for k in state.unseen]
        layers.append(pdk.Layer("ScatterplotLayer", id="unseen", data=unseen, get_position="position",
                                get_fill_color=[100, 116, 139, 150], get_radius=9))

    # Blitze der letzten Minute als Zickzack (gemeldete gelb, nicht erfasste nur im Simulationsmodus)
    reported = set(state.reported.tolist())
    bolts = [{"path": _zigzag(storm.lon[k], storm.lat[k],
                              houses.height_m[storm.hit[k]] if storm.hit[k] >= 0 else 0.0, int(k)),
              "color": FLASH_YELLOW + [255] if k in reported else [148, 163, 184, 200]}
             for k in state.flashes if k in reported or show_unseen]
    layers.append(pdk.Layer("PathLayer", id="bolts", data=bolts, get_path="path", get_color="color",
                            width_min_pixels=1, width_max_pixels=3, get_width=1))

    # Gewitter (geschätzt aus den Meldungen): gefüllter Kreis = Kern jetzt, Ring = Position in 15 min,
    # Pfeil = Zugrichtung, beides direkt auf der Karte beschriftet.
    if state.center_now and state.center_forecast:
        (x0, y0), (x1, y1) = state.center_now, state.center_forecast
        now, then = ht.to_lonlat(houses, (x0, y0)), ht.to_lonlat(houses, (x1, y1))
        arrow = [[list(now), list(then)]]
        length = float(np.hypot(x1 - x0, y1 - y0))
        if length > 1:
            ux, uy = (x1 - x0) / length, (y1 - y0) / length
            for angle in (0.45, -0.45):         # Pfeilspitze: zwei kurze Schenkel am Ende
                c, s = np.cos(angle), np.sin(angle)
                bx, by = x1 - 90 * (ux * c - uy * s), y1 - 90 * (ux * s + uy * c)
                arrow.append([list(then), list(ht.to_lonlat(houses, (bx, by)))])
        layers += [
            pdk.Layer("ScatterplotLayer", id="cells",
                      data=[{"position": list(now), "fill": STORM_VIOLET + [45], "line": STORM_VIOLET + [230]},
                            {"position": list(then), "fill": [0, 0, 0, 0], "line": STORM_VIOLET + [170]}],
                      get_position="position", get_fill_color="fill", get_line_color="line",
                      stroked=True, filled=True, get_radius=ht.ETA_RADIUS_M, line_width_min_pixels=2,
                      parameters=ON_TOP),
            pdk.Layer("PathLayer", id="track", data=[{"path": p} for p in arrow], get_path="path",
                      get_color=STORM_VIOLET + [230], width_min_pixels=4, get_width=6, cap_rounded=True,
                      parameters=ON_TOP),
            pdk.Layer("TextLayer", id="storm_labels",
                      data=[{"position": list(now), "text": t("house_storm_now")},
                            {"position": list(then), "text": t("house_storm_later", lead=int(ht.FORECAST_LEAD_MIN))}],
                      get_position="position", get_text="text", get_size=14, size_min_pixels=13,
                      get_color=[255, 255, 255],
                      background=True, get_background_color=STORM_VIOLET + [235], background_padding=[6, 3],
                      billboard=True, character_set=pdk.types.String("auto"),
                      font_family=pdk.types.String("Source Sans Pro, sans-serif"), parameters=ON_TOP),
        ]

    # Beschriftung: Kundenhaus groß in Blau über der Markierung, andere Kunden klein
    labels = [{"position": [houses.lon[i], houses.lat[i], float(houses.height_m[i] + block[i]) + 10],
               "text": names.get(c, c)}
              for i, c in enumerate(houses.customer_id) if c and i != focus and extras["other_labels"]]
    # Konstante Strings als pdk.types.String, sonst wertet pydeck sie als Ausdruck aus ("@@=auto").
    font, charset = pdk.types.String("Source Sans Pro, sans-serif"), pdk.types.String("auto")
    layers += [
        pdk.Layer("TextLayer", id="labels", data=labels, get_position="position", get_text="text",
                  get_size=13, get_color=[15, 23, 42], background=True, get_background_color=[255, 255, 255, 230],
                  billboard=True, character_set=charset, font_family=font),
        pdk.Layer("TextLayer", id="focus_label",
                  data=[{"position": [houses.lon[focus], houses.lat[focus], focus_top + BEACON_M],
                         "text": names.get(houses.customer_id[focus], houses.customer_id[focus])}],
                  get_position="position", get_text="text", get_size=17, get_color=[255, 255, 255],
                  background=True, get_background_color=ALLIANZ_BLUE + [255], background_padding=[8, 4],
                  get_text_anchor=pdk.types.String("middle"), get_alignment_baseline=pdk.types.String("bottom"), billboard=True,
                  character_set=charset, font_family=font, font_weight=700),
    ]

    return pdk.Deck(
        layers=layers, map_style=MAP_STYLE,
        initial_view_state=pdk.ViewState(latitude=float(houses.lat[focus]), longitude=float(houses.lon[focus]),
                                         zoom=FOCUS_ZOOM, pitch=55, bearing=VIEW_BEARING),
        tooltip={"html": "<b>{title}</b><br/>{kind} · {dims}<br/>" + t("house_tooltip"),
                 "style": {"fontSize": "12px"}},
    )


# ------------------------------------------------------------
# Haus-Twin und Risikoliste
# ------------------------------------------------------------

def _house_card(houses: ht.Houses, state: ht.LiveState, i: int, focus: int, names: dict[str, str]) -> None:
    customer = houses.customer_id[i]
    focus_name = names.get(houses.customer_id[focus], houses.customer_id[focus])
    with st.container(border=True, key="house_card"):
        if i == focus:
            st.markdown(f"**:material/home_pin: {t('house_card_customer', name=focus_name)}**")
            st.caption(f"{houses.address[i]} · {t('house_card_hint')}")
        else:
            st.markdown(f"**:material/home: {houses.address[i]}**")
            st.caption(t("house_card_other_customer", name=names.get(customer, customer)) if customer
                       else t("house_card_neighbor"))
            st.button(t("house_back", name=focus_name), icon=":material/undo:", key="house_back",
                      on_click=_back_to_focus, width="stretch")
        # untereinander: die Spalte neben der Karte ist für zwei Kennzahlen nebeneinander zu schmal
        st.metric(t("house_risk_now"), _pct(state.p_now[i]), border=True)
        st.metric(t("house_risk_forecast"), _pct(state.p_forecast[i]), border=True)
        st.metric(t("house_eta"), _eta_text(state.eta_min[i]), border=True)
        st.metric(t("house_damage"), f"{state.expected_damage_eur[i]:,.0f} €".replace(",", "."), border=True)
        st.caption(t("house_evidence", sensors=int(state.nearby_sensors[i]), reports=int(state.nearby_reports[i]),
                     radius=int(ht.KERNEL_SIGMA_M), window=int(ht.WINDOW_MIN)))
        if houses.has_sensor[i]:
            st.success(t("house_rec_sensor"), icon=":material/verified_user:")
        else:
            neighbors = int((np.hypot(houses.x - houses.x[i], houses.y - houses.y[i]) <= ht.KERNEL_SIGMA_M).sum() - 1)
            st.warning(t("house_rec_no_sensor", n=neighbors,
                         p=f"{1 - ht.PROTECTION_FACTOR:.0%}".replace("%", " %")), icon=":material/bolt:")
        if customer and state.p_now[i] >= 0.05:
            st.button(t("house_warn_one"), icon=":material/notifications_active:", key="house_warn_one",
                      width="stretch", on_click=_toast,
                      args=(t("house_warn_one_done", name=names.get(customer, customer)),))
        rows = [
            (t("house_fact_type"), _type_label(houses.building_type[i])),
            (t("house_fact_dims"), f"{houses.length_m[i]:.0f} × {houses.width_m[i]:.0f} m, "
                                   f"{houses.height_m[i]:.0f} m ({houses.floors[i]} {t('house_floors')})"),
            (t("house_fact_footprint"), f"{houses.footprint_m2[i]:,.0f} m²".replace(",", ".")),
            (t("house_fact_collection"), f"{houses.collection_area_m2[i]:,.0f} m²".replace(",", ".")),
            (t("house_fact_year"), str(houses.year[i]) if houses.year[i] else t("house_unknown")),
            (t("house_fact_sensor"), t("house_yes") if houses.has_sensor[i] else t("house_no")),
            (t("house_fact_source"), t("house_source_customer") if customer else t("house_source_osm")),
        ]
        st.table(pd.DataFrame(rows, columns=[t("house_fact"), t("house_value")]).set_index(t("house_fact")))


def _back_to_focus() -> None:
    """Neuer Kartenschlüssel: Auswahl weg, Kamera zurück aufs Kundenhaus."""
    st.session_state.house_map_version = st.session_state.get("house_map_version", 0) + 1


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
        t("house_col_address"): [houses.address[i] for i in top],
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
