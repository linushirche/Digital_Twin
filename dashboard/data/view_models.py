"""
Datenmodell der Oberfläche: Kunde, Versicherung, Ereignis, Kategorien und Status.

Befüllt werden die Klassen in twin_data.py aus dem Digital Twin. Die Darstellung
liest ausschließlich diese Strukturen.
"""
from __future__ import annotations

from dataclasses import dataclass, field


# ============================================================
# Datenmodell
# ============================================================

# Beschreibt eine fachliche Kategorie (Prävention, Deckungslücke, Cross-Sell).
# "order" bildet die verbindliche Priorisierung ab: Fürsorge vor Vertrieb.
@dataclass(frozen=True)
class Category:
    """Fachliche Kategorie einer Empfehlung inklusive Anzeigename und Rangfolge."""

    key: str
    label: str
    order: int
    description: str


# Beschreibt den Status einer Versicherung. Symbol und Text werden immer
# zusammen angezeigt, damit der Status nie nur über Farbe erkennbar ist.
@dataclass(frozen=True)
class CoverageStatus:
    """Anzeigestatus einer Versicherungssparte (Text, Symbol und CSS-Variante)."""

    key: str
    label: str
    symbol: str


# Kennzahl im Kopf der Versicherungsdetailseite (z. B. „Vertragsstatus: Nicht enthalten“).
# "tone" steuert die Farbe: danger, warning, info oder ok.
@dataclass
class Kpi:
    """Kurze Statuskennzahl mit Bezeichnung, Wert, Symbol und Farbton."""

    label: str
    value: str
    icon: str
    tone: str


# Ein Signal aus dem Content Enrichment: Prognose mit Wahrscheinlichkeit und Herkunft.
# Später liefert hier das Modell bzw. die Enrichment-Pipeline die Werte.
@dataclass
class Signal:
    """Modellbasierte Einschätzung (0–1) mit Titel, verwendeten Merkmalen und Symbol."""

    title: str
    probability: float
    sources: list[str]
    icon: str


# Ein Grund im Bereich „Warum diese Einschätzung?“ mit aufklappbarer Erläuterung.
@dataclass
class Reason:
    """Begründung aus einer Datenquelle inklusive Kurztext und ausführlicher Erläuterung."""

    icon: str
    title: str
    summary: str
    detail: str = ""
    show_contract: bool = False


# Eine Versicherungssparte des Kunden. Übersicht und Versicherungsdetailseite
# lesen ausschließlich aus diesem Objekt.
@dataclass
class Coverage:
    """Versicherungssparte eines Kunden mit Vertrag, Prognosen, Begründungen und Empfehlung."""

    key: str
    label: str
    icon: str
    status: str
    contract: dict[str, str] = field(default_factory=dict)
    recommendation: str = ""
    sources: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    # Ausführlicher Name im Kopf der Detailseite, z. B. „Elementarschutz“.
    title: str = ""
    kpis: list[Kpi] = field(default_factory=list)
    # Ergebnisse aus dem Content Enrichment, sortiert nach Wahrscheinlichkeit.
    signals: list[Signal] = field(default_factory=list)
    reasons: list[Reason] = field(default_factory=list)
    action_title: str = ""
    benefit: str = ""
    # Kategorie der Handlungsempfehlung (prevention, gap, cross_sell) oder None für neutral.
    action_category: str | None = None
    action_icon: str = ""
    consent: str = "Nutzung der Vertragsdaten im Rahmen der bestehenden Kundenbeziehung."
    # Zu welchem Twin die Sparte gehört: "person" (Haftpflicht, Kfz) oder "house" (Hausrat, Elementar).
    area: str = "person"

    # Ergänzt fehlende Angaben mit Standardwerten passend zum Status, damit auch
    # Verträge ohne Auffälligkeiten eine vollständige Detailseite erhalten.
    def __post_init__(self) -> None:
        """Füllt Titel, Kennzahlen, Begründungen und Empfehlungstitel mit Standardwerten."""
        self.title = self.title or self.label
        self.action_icon = self.action_icon or self.icon
        if not self.kpis:
            self.kpis = DEFAULT_KPIS[self.status]
        if not self.reasons:
            summary = "Baustein enthalten" if self.status in ("protected", "review") else "Baustein nicht enthalten"
            self.reasons = [Reason("file", "Vertragsdaten", summary, show_contract=True)]
        if not self.action_title:
            self.action_title = (
                "Kein akuter Handlungsbedarf" if self.status == "protected"
                else "Bei nächster Gelegenheit ansprechen"
            )


# Ein Eintrag der Ereignis-Timeline im Kundendetail.
@dataclass
class Event:
    """Ereignis in der Kundenhistorie, z. B. Wetterwarnung, Umzug oder Schadenfall."""

    when: str
    title: str
    icon: str
    is_new: bool = False
    # "life" (Lebensereignis oder gemeldetes Risiko) oder "claim" (Schadenfall).
    kind: str = "life"
    # Zu welchem Twin das Ereignis gehört: "person" oder "house".
    area: str = "person"


# Zentraler Kundendatensatz. Jede Komponente der Oberfläche liest nur aus
# diesem Objekt, fachliche Texte stehen damit an genau einer Stelle.
@dataclass
class Customer:
    """Vollständiger Kundendatensatz für Liste, Detailansicht und Gesprächsvorbereitung."""

    id: str
    name: str
    salutation: str
    age: int | str
    city: str
    housing: str
    priority: int
    category: str
    urgency: str
    topic_icon: str
    reason: str
    headline: str
    situation: list[str]
    recommendation: str
    benefit: str
    last_contact: str
    sources: list[str]
    explanation: list[str]
    coverages: list[Coverage]
    events: list[Event]
    conversation_opening: str
    conversation_questions: list[str]
    conversation_goal: str
    # Handlungsempfehlung aus dem Digital Twin (NextBestAction als Dict).
    next_action: dict | None = None
    # Gebäudesteckbrief für den Haus-Twin: type, year, riskzone, basement, floors, smoke_detector.
    building: dict = field(default_factory=dict)


# ============================================================
# Stammdaten für Darstellung und Priorisierung
# ============================================================

# Kategorien in fachlicher Reihenfolge: 1 = Prävention, 2 = Deckungslücke, 3 = Cross-Sell.
# Die Schlüssel entsprechen den Kategorien aus ../interface.py (prevention, gap, cross_sell).
CATEGORIES: dict[str, Category] = {
    "retention": Category("retention", "KUNDENBINDUNG", 0, "Vertrauen erhalten"),
    "prevention": Category("prevention", "PRÄVENTION", 1, "Schäden verhindern"),
    "gap": Category("gap", "DECKUNGSLÜCKE", 2, "Deckungslücken schließen"),
    "cross_sell": Category("cross_sell", "CROSS-SELL", 3, "Passende Ergänzungen anbieten"),
}

# Mögliche Status einer Versicherungssparte mit Text und ergänzendem Symbol.
COVERAGE_STATUS: dict[str, CoverageStatus] = {
    "protected": CoverageStatus("protected", "Geschützt", "check"),
    "review": CoverageStatus("review", "Vertrag prüfen", "alert"),
    "check": CoverageStatus("check", "Lücke prüfen", "alert"),
    "missing": CoverageStatus("missing", "Nicht vorhanden", "minus"),
}

# Standard-Kennzahlen je Status für Versicherungen ohne eigene Angaben.
DEFAULT_KPIS: dict[str, list[Kpi]] = {
    "protected": [
        Kpi("Vertragsstatus", "Enthalten", "file", "ok"),
        Kpi("Aktuelle Risikolage", "Unauffällig", "shield", "ok"),
        Kpi("Handlungsbedarf", "Keiner", "calendar", "ok"),
    ],
    "review": [
        Kpi("Vertragsstatus", "Enthalten", "file", "ok"),
        Kpi("Aktuelle Risikolage", "Auffällig", "warning", "warning"),
        Kpi("Handlungsbedarf", "Zeitnah", "calendar", "warning"),
    ],
    "check": [
        Kpi("Vertragsstatus", "Prüfen", "file", "warning"),
        Kpi("Aktuelle Risikolage", "Unklar", "warning", "info"),
        Kpi("Handlungsbedarf", "Bei Gelegenheit", "calendar", "info"),
    ],
    "missing": [
        Kpi("Vertragsstatus", "Nicht vorhanden", "file", "info"),
        Kpi("Aktuelle Risikolage", "Unauffällig", "shield", "ok"),
        Kpi("Handlungsbedarf", "Bei Gelegenheit", "calendar", "info"),
    ],
}

# Angemeldeter Berater (Hauptnutzer des Prototyps).
ADVISOR = {"first_name": "Markus", "last_name": "Weber"}
