"""
Kundendetailansicht (rechte Spalte).

Oben steht, was unabhängig von der Ansicht gilt: nächster Schritt (mit „Warum sehe ich das?“) und Gesprächsvorbereitung.
Darunter wählt der Berater, welchen Twin er sich ansieht:

    Person  Steckbrief mit Lebensereignissen, Absicherung der Person (Haftpflicht, Kfz), Lebensereignisse, Life-Event-Prognosen, ähnliche Kunden
    Haus    Gebäude, Absicherung von Wohnung und Hausrat (Hausrat, Elementar), Schäden und Meldungen,
            Gefahren-Prognosen, regionale Risiken, Haus-Twins 3D

Regel für die Zuordnung: Wirkt etwas auf den Ort, gehört es zum Haus; hängt es an der Lebenslage, zur Person.
Alle Inhalte stammen aus dem übergebenen Customer-Objekt (data/twin_data.py).
"""
from __future__ import annotations

import streamlit as st

from components.ai import ai_available, conversation_report
from components.house_view import render_house_preview, render_house_twins
from components.region_view import render_region_view
from components.twin_view import GROUP_EVENT, GROUP_RISK, render_prognosis, render_similar
from components.ui import category_class, esc, html_list, icon, render_html, status_badge
from data.view_models import Customer, Event
from i18n import t, tr
from state import open_coverage, toggle_guide

# Spaltenaufteilung von Kundenkopf und „Nächster Schritt“ (müssen gleich sein, sonst stehen die Trenner versetzt).
NEXT_STEP_COLUMNS = [1.7, 1]

# Die beiden Twins eines Kunden mit Symbol für den Umschalter.
TWIN_SCOPES = {"person": ":material/person:", "house": ":material/home:"}


# Einstiegspunkt der Detailansicht; setzt die Bereiche in fester Reihenfolge zusammen.
def render_customer_detail(customer: Customer) -> None:
    """Rendert Kopf, nächsten Schritt und die gewählte Twin-Ansicht (Person oder Haus)."""
    with st.container(key="detail_panel"):
        render_next_step(customer)
        if st.session_state.guide_open and not render_ai_report(customer):
            render_conversation_guide(customer)      # regelbasierter Leitfaden als Fallback
        scope = st.segmented_control(
            t("twin_scope"),
            options=list(TWIN_SCOPES),
            format_func=lambda key: f"{TWIN_SCOPES[key]} {t(f'scope_{key}')}",
            key="detail_tab",
            required=True,
            label_visibility="collapsed",
            width="stretch",
            persist_state="page",    # bleibt erhalten, während die Versicherungsdetailseite offen ist
        )
        if scope == "house":
            render_house_twin(customer)
        else:
            render_person_twin(customer)


# ------------------------------------------------------------
# Nächster Schritt (Handlungsempfehlung aus dem Digital Twin)
# ------------------------------------------------------------

# Ein Block für die Kernfrage des Beraters: was tun, warum, wann, wie sicher, mit welchem Nutzen.
def render_next_step(customer: Customer) -> None:
    """Zeigt die empfohlene Handlung mit Begründung, Zeitpunkt, Konfidenz, Belegen und weiteren Themen."""
    action = customer.next_action or {}
    has_action = bool(action) and action.get("action_type") != "none"
    if has_action:
        title = esc(action["label"]) + (" · " + esc(action["product"]) if action.get("product") else "")
        reason = esc(action["reason"])
        timing = esc(action["timing"])
        confidence = t("percent", n=int(round(action["confidence"] * 100)))
    else:
        title = esc(customer.headline)
        reason = "".join(f"<span>{esc(line)}</span>" for line in customer.situation)
        timing, confidence = esc(customer.urgency), "–"
    signals = action.get("signals") or []
    alternatives = action.get("alternatives") or []
    category = category_class(customer.category)
    with st.container(key=f"reco_box_{customer.category}"):
        left, right = st.columns(NEXT_STEP_COLUMNS, gap="medium")
        with left:
            render_html(
                f"""
                <div class="c360-reco {category}">
                    <div class="c360-reco-head">
                        <span class="c360-icon-circle c360-icon-circle-lg">{icon(customer.topic_icon)}</span>
                        <div>
                            <div class="c360-kicker">{t("next_step")}</div>
                            <div class="c360-reco-title" role="heading" aria-level="2">{title}</div>
                        </div>
                    </div>
                    <div class="c360-reco-text"><span>{reason}</span></div>
                </div>
                """
            )
        with right:
            render_html(
                f"""
                <div class="c360-reco-side {category}">
                    <dl class="c360-next-facts">
                        <div><dt>{t("nba_timing")}</dt><dd>{timing}</dd></div>
                        <div><dt>{t("nba_confidence")}</dt><dd>{confidence}</dd></div>
                    </dl>
                    <div class="c360-benefit">{icon("shield", "c360-icon c360-icon-sm")}<span>{t("customer_benefit", text=esc(customer.benefit))}</span></div>
                </div>
                """
            )
            label = t("close_preparation") if st.session_state.guide_open else t("prepare_conversation")
            st.button(
                label,
                key=f"guide_toggle_{customer.id}",
                type="primary",
                icon=":material/description:",
                on_click=toggle_guide,
            )
        # Standardmäßig eingeklappt: der Berater sieht zuerst nur, was zu tun ist.
        # Darin auch „Warum sehe ich das?“: welche Daten zur Empfehlung geführt haben (früher im Kundenkopf).
        more = html_list(alternatives) if alternatives else f'<p class="c360-muted">{t("nba_no_alternatives")}</p>'
        evidence = (
            f'<div><div class="c360-label">{t("nba_signals")}</div>{html_list(signals)}</div>'
            f'<div><div class="c360-label">{t("nba_alternatives")}</div>{more}</div>'
        ) if signals or alternatives else ""
        sources = " · ".join(esc(s) for s in customer.sources)
        with st.expander(t("nba_details"), key=f"next_evidence_{customer.id}"):
            render_html(
                f'<div class="c360-guide-grid c360-next-evidence">{evidence}'
                f'<div class="c360-why"><div class="c360-label">{t("why_see_this")}</div>'
                f'{html_list(customer.explanation)}<div class="c360-sources">{sources}</div></div></div>'
                f'<div class="c360-note">{icon("info", "c360-icon c360-icon-sm")}<span>{t("why_note")}</span></div>'
            )


# ------------------------------------------------------------
# KI-Bericht (Claude) zur Gesprächsvorbereitung
# ------------------------------------------------------------

def render_ai_report(customer: Customer) -> bool:
    """Knapper KI-Bericht. Gibt True zurück, wenn er angezeigt wurde, sonst folgt der regelbasierte Leitfaden."""
    if not ai_available():
        st.info(t("ai_no_key"))
        return False
    with st.spinner(t("ai_generating")):
        report = conversation_report(customer.id, st.session_state.lang, customer.name)
    if report is None:
        return False
    if report.startswith("__error__:"):
        st.warning(t("ai_error", error=report.removeprefix("__error__:")[:200]))
        return False
    with st.container(key="ai_report_box"):
        st.markdown(f"**{t('ai_report_title', name=customer.name)}**")
        st.markdown(report)
        st.caption(t("ai_report_note"))
    return True


# ------------------------------------------------------------
# Gesprächsvorbereitung
# ------------------------------------------------------------

# Erscheint unter der Empfehlung, sobald „Gespräch vorbereiten“ geklickt wurde.
def render_conversation_guide(customer: Customer) -> None:
    """Zeigt Gesprächseinstieg, mögliche und vorgemerkte Fragen sowie das Ziel des Gesprächs."""
    # Fragen, die auf einer Versicherungsdetailseite mit „Im Gespräch klären“ vorgemerkt wurden.
    noted = [
        question
        for coverage in customer.coverages
        for index, question in enumerate(coverage.open_questions)
        if f"{customer.id}|{coverage.key}|{index}" in st.session_state.noted_questions
    ]
    questions = customer.conversation_questions + noted
    with st.container(key="guide_box"):
        render_html(
            f"""
            <div class="c360-guide">
                <div class="c360-guide-title" role="heading" aria-level="3">{icon("file")}<span>{t("guide_title", name=esc(customer.name))}</span></div>
                <div class="c360-guide-grid">
                    <div>
                        <div class="c360-label">{t("guide_opening")}</div>
                        <blockquote class="c360-quote">{t("quote", text=esc(customer.conversation_opening))}</blockquote>
                    </div>
                    <div>
                        <div class="c360-label">{t("guide_questions")}</div>
                        {html_list(questions, ordered=True)}
                    </div>
                </div>
                <div class="c360-goal">{icon("target", "c360-icon c360-icon-sm")}<span><strong>{t("guide_goal")}</strong> {esc(customer.conversation_goal)}</span></div>
            </div>
            """
        )


# ------------------------------------------------------------
# Twin-Ansichten Person und Haus
# ------------------------------------------------------------

# Person: alles, was an der Lebenslage hängt.
def render_person_twin(customer: Customer) -> None:
    """Steckbrief, Absicherung der Person, Lebensereignisse, eigene Schäden, Life-Event-Prognosen und ähnliche Kunden."""
    render_person(customer)
    render_coverage_cards(customer, "person")
    claims = [e for e in customer.events if e.area == "person" and e.kind == "claim"]
    if claims:
        render_timeline(t("claims_title"), claims)
    with st.container(key="twin_sections"):
        # on_change="rerun": nur der offene Reiter wird berechnet.
        prognosis, similar = st.tabs([
            f":material/monitoring: {t('person_prognosis_tab')}",
            f":material/groups: {t('twin_similar_tab')}",
        ], key="person_section", on_change="rerun")
        if prognosis.open:
            with prognosis:
                render_prognosis(customer.id, GROUP_EVENT)
        if similar.open:
            with similar:
                render_similar(customer.id)


# Haus: alles, was auf den Ort wirkt – Wohnung, Hausrat, Gebäude und Umgebung.
def render_house_twin(customer: Customer) -> None:
    """Gebäude, Absicherung von Wohnung und Hausrat, Schäden und Meldungen, Gefahren, Region und 3D-Karte."""
    render_building(customer)
    render_coverage_cards(customer, "house")
    render_timeline(t("house_events_title"), [e for e in customer.events if e.area == "house"], t("no_claims"))
    with st.container(key="twin_sections"):
        if st.session_state.pop("scroll_to_twin_sections", False):
            st.html(SCROLL_SCRIPT, unsafe_allow_javascript=True)
        # on_change="rerun": nur der offene Reiter wird berechnet (3D-Karte und Heatmap sind teuer).
        prognosis, regional, houses = st.tabs([
            f":material/monitoring: {t('house_prognosis_tab')}",
            f":material/map: {t('twin_region_tab')}",
            houses_tab_label(),
        ], key="house_section", on_change="rerun")
        if prognosis.open:
            with prognosis:
                render_prognosis(customer.id, GROUP_RISK)
        if regional.open:
            with regional:
                render_region_view(customer.id)
        if houses.open:
            with houses:
                render_house_twins(customer.id)


# Nach dem Klick auf „Zur 3D-Twin-Ansicht“ zu den Reitern scrollen (sie liegen unterhalb der Absicherung).
SCROLL_SCRIPT = """<script>
setTimeout(() => document.querySelector('.st-key-twin_sections')?.scrollIntoView({behavior: 'smooth', block: 'start'}), 300);
</script>"""


def houses_tab_label() -> str:
    return f":material/location_city: {t('twin_houses_tab')}"


def open_house_twins() -> None:
    """Öffnet den Reiter Haus-Twins 3D und scrollt dorthin."""
    st.session_state.house_section = houses_tab_label()
    st.session_state.scroll_to_twin_sections = True


# Steckbrief der Person, gleich aufgebaut wie der des Gebäudes: Fakten links, Lebensereignisse rechts.
def render_person(customer: Customer) -> None:
    """Zeigt Name, Kunden-ID, Alter, Wohnort, Wohnsituation und letzten Kontakt neben den Lebensereignissen."""
    facts = [
        ("person_name", esc(customer.name)),
        ("person_id", esc(customer.id)),
        ("person_age", t("years", n=customer.age)),
        ("person_city", esc(customer.city)),
        ("person_housing", esc(customer.housing)),
        ("person_last_contact", esc(customer.last_contact)),
    ]
    items = "".join(f"<div><dt>{t(key)}</dt><dd>{value}</dd></div>" for key, value in facts)
    render_html(f'<div class="c360-section-title" role="heading" aria-level="3">{t("person_title")}</div>')
    facts_column, events_column = st.columns(2, gap="medium")
    # Beide Karten gleich hoch, damit sie unten bündig enden (wie Gebäudefakten und 3D-Vorschau).
    with facts_column, st.container(key="person_facts", height="stretch"):
        render_html(f'<dl class="c360-facts">{items}</dl>')
    with events_column, st.container(key="person_events", height="stretch"):
        render_timeline(
            t("life_events_title"), [e for e in customer.events if e.area == "person" and e.kind == "life"],
            t("no_events"),
        )


# Steckbrief des Gebäudes: Fakten links, 3D-Nahansicht des Haus-Twins rechts.
def render_building(customer: Customer) -> None:
    """Zeigt Gebäudetyp, Baujahr, Risikozone, Keller, Etagen und Rauchmelder neben einer 3D-Vorschau des Hauses."""
    building = customer.building
    if not building:
        return

    def yes_no(value) -> str:
        return t("not_specified") if value is None else t("yes") if value else t("no")

    facts = [
        ("building_type", esc(building["type"])),
        ("building_year", str(building["year"])),
        ("building_zone", str(building["riskzone"])),
        ("building_basement", yes_no(building["basement"])),
        ("building_floors", str(building["floors"])),
        ("building_smoke", yes_no(building["smoke_detector"])),
    ]
    items = "".join(f"<div><dt>{t(key)}</dt><dd>{value}</dd></div>" for key, value in facts)
    render_html(f'<div class="c360-section-title" role="heading" aria-level="3">{t("building_title")}</div>')
    facts_column, preview_column = st.columns([2, 3], gap="medium")
    # Die Faktenkarte wird auf die Höhe von Vorschau + Knopf gestreckt, damit beide Seiten unten bündig enden.
    with facts_column, st.container(key="building_facts", height="stretch"):
        render_html(f'<dl class="c360-facts">{items}</dl>')
    with preview_column, st.container(key="house_preview"):
        if not render_house_preview(customer.id, height=260):
            render_html(f'<div class="c360-preview-empty">{icon("building")}<span>{t("house_preview_missing")}</span></div>')
        st.button(t("house_preview_open"), icon=":material/view_in_ar:", key="house_preview_open",
                  on_click=open_house_twins, width="stretch")


# ------------------------------------------------------------
# Aktuelle Absicherung
# ------------------------------------------------------------

# Zeile mit klickbaren Versicherungskarten; ein Klick öffnet die Versicherungsdetailseite.
def render_coverage_cards(customer: Customer, area: str) -> None:
    """Zeigt die Sparten eines Twins ("person" oder "house") als klickbare Statuskarten."""
    render_html(f'<div class="c360-section-title" role="heading" aria-level="3">{t("current_coverage")}</div>')
    coverages = [coverage for coverage in customer.coverages if coverage.area == area]
    for index, coverage in enumerate(coverages):
        if index % 2 == 0:
            columns = st.columns(2, gap="small")
        with columns[index % 2]:
            with st.container(key=f"covcard_{customer.id}_{coverage.key}"):
                render_html(
                    f"""
                    <div class="c360-cov-card c360-cov-{coverage.status}">
                        <span class="c360-icon-circle">{icon(coverage.icon)}</span>
                        <div>
                            <div class="c360-cov-label">{esc(coverage.label)}</div>
                            {status_badge(coverage.status)}
                        </div>
                        {icon("chevron_right", "c360-icon c360-chevron c360-cov-chevron")}
                    </div>
                    """
                )
                st.button(
                    t("open_coverage", label=tr(coverage.label)),
                    key=f"covpick_{customer.id}_{coverage.key}",
                    on_click=open_coverage,
                    args=(coverage.key,),
                )


# ------------------------------------------------------------
# Ereignisse und Schäden
# ------------------------------------------------------------

# Schlichte vertikale Timeline ohne Diagrammbibliothek; neue Einträge erhalten einen roten Punkt.
def render_timeline(title: str, events: list[Event], empty_text: str | None = None) -> None:
    """Zeigt Ereignisse oder Schäden als vertikale Zeitleiste; ohne Einträge den Hinweistext."""
    heading = f'<div class="c360-section-title" role="heading" aria-level="3">{title}</div>'
    if not events:
        if empty_text:
            render_html(f'{heading}<div class="c360-muted">{empty_text}</div>')
        return
    items = ""
    for event in events:
        new_class = " is-new" if event.is_new else ""
        new_label = f'<span class="c360-new-label">{t("new")}</span>' if event.is_new else ""
        items += (
            f'<li class="c360-tl-item{new_class}">'
            f'<span class="c360-tl-dot"></span>'
            f'<span class="c360-icon-circle c360-icon-circle-sm">{icon(event.icon)}</span>'
            f'<span><strong>{esc(event.when)}</strong><span class="c360-sep">·</span>{esc(event.title)}</span>'
            f"{new_label}</li>"
        )
    render_html(f'{heading}<ol class="c360-timeline">{items}</ol>')
