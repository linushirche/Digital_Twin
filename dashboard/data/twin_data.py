"""
Bereitet die Digital Twins aller Kunden für die Oberfläche auf.

Kunden kommen über data_loader, alle Werte aus dem DigitalTwin. Diese Datei kennt keine
CSV-Dateien; eine andere Datenquelle betrifft nur den Loader. Erzeugt werden dieselben
Datenklassen wie in view_models.py, damit die Oberfläche unverändert bleibt.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

from data.view_models import CATEGORIES, Coverage, Customer, Event, Reason, Signal
from i18n import current_language

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Projektmodule (data_loader, digital_twin) liegen oberhalb von dashboard/.
sys.path.append(str(PROJECT_ROOT))
from dataclasses import asdict  # noqa: E402
from data_loader import display_name, load_all_customers, salutation  # noqa: E402
from digital_twin import DigitalTwin  # noqa: E402
from models import TODAY, event_label  # noqa: E402
from models import Customer as TwinCustomer  # noqa: E402
import texts  # noqa: E402

CONFIG_PATH = PROJECT_ROOT / "config.toml"

# Life Event -> Symbol; Namen in texts.toml [engine.event]
EVENT_ICONS = {
    "kind": "heart", "auto": "target", "ebike": "bike", "moving_home": "house", "household_change": "home",
    "new_pet": "heart", "weather_risk": "cloud_rain", "burglary_risk": "shield", "mobility_change": "map_pin",
    "behavior_change": "user", "home_renovation": "building", "marriage": "users", "retirement": "calendar",
}

# Zuordnung zu den Ansichten Person und Haus. Regel: Wirkt etwas auf den Ort (Wohnung, Hausrat, Gebäude),
# gehört es zum Haus; hängt es an der Lebenslage, zur Person.
HOUSE_EVENTS = {"weather_risk", "burglary_risk"}          # gemeldete Risiken am Wohnort
PERSON_CLAIMS = {"vehicle_theft", "cyber_fraud"}          # alle anderen Schäden betreffen Hausrat oder Gebäude

# Empfehlungen (Schlüssel aus config.toml) -> Versicherungssparte im Dashboard.
PRODUCT_COVERAGE = {
    "family_liability": "haftpflicht",
    "car_insurance": "kfz",
    "natural_hazards": "elementar",
    "smoke_detector": "hausrat",
    "water_sensor": "hausrat",
    "contents_sum": "hausrat",
    "moving_check": "hausrat",
    "burglary_protection": "hausrat",
    "claim_followup": "hausrat",
    "bike_module": "hausrat",
    "household_check": "hausrat",
    "renovation_sum": "hausrat",
    "burglary_advice": "hausrat",
    "storm_prevention": "elementar",
    "partner_tariff": "haftpflicht",
    "pet_liability": "haftpflicht",
    "mobility_check": "kfz",
    # retirement_check und needs_review gehören zu keiner der vier Sparten: nur Kundenkarte und nächste Handlung
}
PRODUCT_ICONS = {
    "family_liability": "heart",
    "car_insurance": "target",
    "natural_hazards": "umbrella",
    "smoke_detector": "warning",
    "water_sensor": "waves",
    "contents_sum": "house",
    "moving_check": "house",
    "burglary_protection": "shield",
    "claim_followup": "heart",
    "bike_module": "bike",
    "household_check": "home",
    "renovation_sum": "building",
    "burglary_advice": "shield",
    "storm_prevention": "cloud_rain",
    "partner_tariff": "users",
    "pet_liability": "shield",
    "mobility_check": "map_pin",
    "retirement_check": "calendar",
    "needs_review": "message",
}
# Produktnamen, die schon eine Handlung sind ("Rauchmelder prüfen"): ohne "besprechen" anzeigen
ACTION_PRODUCTS = {"claim_followup", "smoke_detector", "water_sensor", "contents_sum", "burglary_protection"}
# Sparte: (Symbol, Gefahren aus config.toml, Life Events aus config.toml, Twin); Bezeichnung in texts.toml [data.coverage]
COVERAGES = {
    "hausrat": ("house", ["feuer", "leitungswasser", "einbruch"], ["moving_home", "household_change", "home_renovation"], "house"),
    "elementar": ("waves", ["hochwasser"], [], "house"),
    "haftpflicht": ("shield", [], ["kind", "marriage", "new_pet"], "person"),
    "kfz": ("target", [], ["auto", "ebike", "mobility_change"], "person"),
}
HAZARD_ICONS = {"feuer": "warning", "hochwasser": "waves", "leitungswasser": "building", "einbruch": "shield"}
SOURCES = ["customer", "building", "events", "claims"]          # texts.toml [data.source]


def _sources(lang: str) -> list[str]:
    return [texts.label("data.source", key, lang) for key in SOURCES]


def _signals(names, results, icons, lang: str) -> list[Signal]:
    return [
        Signal(
            results[name].label,
            results[name].p_12m,
            list(results[name].drivers) or [texts.text("data.text.base_rate", lang)],
            icons.get(name, "info"),
        )
        for name in names
        if name in results
    ]


def _build_coverages(twin: DigitalTwin, recommendations, risks, events) -> list[Coverage]:
    lang = twin.lang
    text = lambda key, **values: texts.text(f"data.text.{key}", lang, **values)  # noqa: E731
    coverages = []
    for key, (coverage_icon, hazards, life_events, area) in COVERAGES.items():
        recs = [r for r in recommendations if PRODUCT_COVERAGE.get(r.key) == key]
        # Vorhandener Vertrag mit offener Empfehlung (z. B. abgelehnter Schadenfall) ist nicht "geschützt".
        if twin.has(key) or any(c.startswith(key + "_") for c in twin.person.contracts):
            status = "review" if recs else "protected"
        elif recs:
            status = "check"
        else:
            status = "missing"

        signals = _signals(hazards, risks, HAZARD_ICONS, lang) + _signals(
            life_events, events, {e: EVENT_ICONS.get(e, "calendar") for e in life_events}, lang
        )
        signals.sort(key=lambda s: s.probability, reverse=True)
        reasons = [
            Reason(
                s.icon,
                s.title,
                text("reason_probability", p=s.probability),
                text("reason_drivers", drivers=", ".join(s.sources)),
            )
            for s in signals
        ]
        reasons.append(Reason("file", text("contract_title"), text("no_contract"), show_contract=True))
        top = recs[0] if recs else None
        coverages.append(
            Coverage(
                key=key,
                label=texts.label("data.coverage", key, lang),
                icon=coverage_icon,
                status=status,
                contract={text("contract_status"): text("no_contract")},
                recommendation=" ".join(r.reason + "." for r in recs) or text("no_action"),
                sources=_sources(lang),
                signals=signals,
                reasons=reasons,
                action_title=text("discuss", product=top.product) if top else "",
                benefit=texts.glossary(CATEGORIES[top.category].description, lang) if top else "",
                action_category=top.category if top else None,
                action_icon=PRODUCT_ICONS.get(top.key, coverage_icon) if top else "",
                consent=text("consent"),
                area=area,
            )
        )
    return coverages


def _build_customer(twin_customer: TwinCustomer, lang: str = texts.DEFAULT_LANGUAGE) -> tuple[tuple, Customer]:
    twin = DigitalTwin(twin_customer, config_path=CONFIG_PATH, lang=lang)
    text = lambda key, **values: texts.text(f"data.text.{key}", lang, **values)  # noqa: E731
    label = lambda path, name: texts.label(path, name, lang)  # noqa: E731
    person, house = twin.person, twin.house
    customer_id = person.customer_id
    risks = twin.risks()
    events = twin.predicted_events()
    recommendations = sorted(
        twin.recommendations(), key=lambda r: (r.priority, CATEGORIES[r.category].order)
    )
    top = recommendations[0] if recommendations else None
    category = top.category if top else "cross_sell"
    rec_priority = top.priority if top else 3
    urgency = label("data.urgency", rec_priority if rec_priority in (1, 2, 3) else 3)
    housing = label("data.building", house.building_type)
    claim_text = lambda c: dict(label=label("engine.claim", c.type), date=texts.date(c.date, lang),  # noqa: E731
                                amount=texts.number(c.damage_eur, lang),
                                status=label("engine.claim_status", c.claim_status))

    timeline = [
        Event(
            event.date.strftime("%d.%m.%Y"),
            event_label(event.type, lang),
            EVENT_ICONS.get(event.type, "calendar"),
            is_new=(TODAY - event.date).days < 90,
            area="house" if event.type in HOUSE_EVENTS else "person",
        )
        for event in sorted(twin.customer.life_events, key=lambda e: e.date, reverse=True)
    ] + [
        Event(
            claim.date.strftime("%d.%m.%Y"),
            text("claim_event", **{k: v for k, v in claim_text(claim).items() if k != "date"}),
            "alert" if claim.claim_status == "rejected" else "file",
            is_new=(TODAY - claim.date).days < 120,
            kind="claim",
            area="person" if claim.type in PERSON_CLAIMS else "house",
        )
        for claim in sorted(twin.customer.incidents, key=lambda c: c.date, reverse=True)
    ]
    timeline.sort(key=lambda e: e.when[6:] + e.when[3:5] + e.when[:2], reverse=True)
    last_claim = max(twin.customer.incidents, key=lambda c: c.date, default=None)
    explanation = [
        text("explain_customer", age=person.age_group, job=label("data.occupation", person.occupation),
             finance=label("data.finance", person.financial_situation),
             since=texts.date(person.customer_since, lang)),
        text("explain_building", housing=housing, year=house.year, zone=house.riskzone,
             basement=text("basement_yes" if house.basement else "basement_no"), floors=house.floors),
        *(text("explain_claim", **claim_text(c)) for c in twin.customer.incidents),
        *(f"{r.product}: {r.reason}." for r in recommendations),
    ]
    max_risk = max((r.p_12m for r in risks.values()), default=0)

    first, last = display_name(customer_id, person.gender)
    title = label("data.salutation", salutation(person.gender)) if salutation(person.gender) else ""
    if top:
        opening_reason = top.reason[0].lower() + top.reason[1:] if lang == "de" else top.reason
    customer = Customer(
        id=customer_id,
        name=f"{first} {last}",
        salutation=f"{title} {last}".strip(),
        age=person.age_group,
        city=person.city or text("not_specified"),
        housing=text("housing", housing=housing, year=house.year),
        priority=0,
        category=category,
        urgency=urgency,
        topic_icon=PRODUCT_ICONS.get(top.key, "info") if top else "info",
        reason=top.reason if top else text("no_findings"),
        headline=text("headline", urgency=urgency) if top else text("no_urgent"),
        situation=[r.reason + "." for r in recommendations[:2]] or [text("no_findings") + "."],
        recommendation=(f"{top.product}." if top.key in ACTION_PRODUCTS
                        else text("recommend_discuss", product=top.product)) if top else text("recommend_fallback"),
        benefit=texts.glossary(CATEGORIES[category].description, lang),
        last_contact=text("last_contact", date=texts.date(last_claim.date, lang)) if last_claim else text("not_specified"),
        sources=_sources(lang),
        explanation=explanation,
        coverages=_build_coverages(twin, recommendations, risks, events),
        events=timeline,
        conversation_opening=text("opening", reason=opening_reason) if top else text("opening_fallback"),
        conversation_questions=[text("question", product=r.product) for r in recommendations[:3]],
        conversation_goal=(
            text("goal", product=top.product, name=title + " " + last if title else first + " " + last)
            if top else text("goal_fallback")
        ),
        next_action=asdict(twin.next_best_action()),
        building={
            "type": housing, "year": house.year, "riskzone": house.riskzone, "basement": house.basement,
            "floors": house.floors, "smoke_detector": twin.iot.smoke_detector if twin.iot else None,
        },
    )
    # Reihenfolge: Empfehlungspriorität, dann frische Signale (Life Event in den letzten 30 Tagen),
    # dann Kategorie (Prävention vor Lücke vor Cross-Sell), dann höchstes Risiko.
    fresh_event = any((TODAY - e.date).days <= 30 for e in twin.customer.life_events) or any(
        c.claim_status == "rejected" and (TODAY - c.date).days <= 180 for c in twin.customer.incidents
    )
    sort_key = (rec_priority, 0 if fresh_event else 1, CATEGORIES[category].order, -max_risk)
    return sort_key, customer


def _data_stamp() -> float:
    folder = PROJECT_ROOT / "generated_demodata"
    files = [*folder.glob("*.csv"), CONFIG_PATH, texts.TEXTS_FILE]
    return max((f.stat().st_mtime for f in files), default=0.0)


# Neu berechnet nur, wenn sich eine CSV, config.toml oder texts.toml ändert; je Sprache einmal.
@st.cache_data(show_spinner=False)
def _customers(stamp: float, lang: str) -> list[Customer]:
    ranked = sorted(
        (_build_customer(twin_customer, lang) for twin_customer in load_all_customers().values()),
        key=lambda item: item[0],
    )
    customers = [customer for _, customer in ranked]
    for rank, customer in enumerate(customers, start=1):
        customer.priority = rank
    return customers


def get_customers() -> list[Customer]:
    """Alle Kunden aus ihren Digital Twins, sortiert nach Kategorie, Empfehlungspriorität und höchstem Risiko."""
    return _customers(_data_stamp(), current_language())


def get_customer(customer_id: str) -> Customer | None:
    """Kunde anhand seiner ID oder None, falls unbekannt."""
    return next((c for c in get_customers() if c.id == customer_id), None)


def prioritized_demo_customers(customers: list[Customer], limit: int = 5) -> list[Customer]:
    selected = []
    prevention_count = 0
    for customer in customers:
        if len(selected) >= limit:
            break
        if customer.category == "prevention":
            if prevention_count >= 2:
                continue
            prevention_count += 1
        selected.append(customer)
    return selected
