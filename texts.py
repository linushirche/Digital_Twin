"""
Zugriff auf texts.toml: alle angezeigten Texte des Projekts in Deutsch und Englisch.

    text("ui.nav_overview", "en")                -> "Overview"
    text("engine.nba.weak", "de", label=…, p=…)  -> Vorlage gefüllt
    label("region", "Bayern", "en")              -> "Bavaria" (Schlüssel mit Sonderzeichen; unbekannt -> Schlüssel)
    glossary("Geschützt", "en")                  -> "Protected"

Deutsch ist die Standardsprache, damit Engine und Kundenportal ohne Angabe unverändert deutsch bleiben.
Die Datei wird neu gelesen, sobald sie sich ändert.
"""
from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path

LANGUAGES = ("de", "en")
DEFAULT_LANGUAGE = LANGUAGES[0]
TEXTS_FILE = Path(__file__).with_name("texts.toml")


@lru_cache(maxsize=2)
def _load(stamp: float) -> dict:
    return tomllib.loads(TEXTS_FILE.read_text(encoding="utf-8"))


def texts() -> dict:
    """Der ganze Inhalt von texts.toml."""
    return _load(TEXTS_FILE.stat().st_mtime)


def section(path: str) -> dict:
    """Ein Abschnitt, z. B. section("engine.driver")."""
    node = texts()
    for part in path.split("."):
        node = node[part]
    return node


def raw(key: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Vorlage ohne Platzhalter zu füllen. key = "abschnitt.unterabschnitt.name"."""
    path, _, name = key.rpartition(".")
    return section(path)[name][lang]


def text(key: str, lang: str = DEFAULT_LANGUAGE, **values: object) -> str:
    """Text zum Schlüssel in der Sprache, Platzhalter gefüllt."""
    template = raw(key, lang)
    return template.format(**values) if values else template


def label(path: str, name: object, lang: str = DEFAULT_LANGUAGE) -> str:
    """Bezeichnung zu einem Datenwert (z. B. Gebäudetyp, Bundesland); unbekannte Werte bleiben, wie sie sind."""
    entry = section(path).get(str(name))
    return entry[lang] if entry else str(name)


def glossary(term: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Fester Einzelbegriff aus dem Glossar; Deutsch ist die Quelle."""
    return term if lang == "de" else texts()["glossary"].get(term, term)


def number(value: float, lang: str = DEFAULT_LANGUAGE) -> str:
    """Ganzzahl mit Tausendertrennzeichen der Sprache (3.200 / 3,200)."""
    return f"{value:,.0f}".replace(",", raw("engine.format.thousands", lang))


def date(value, lang: str = DEFAULT_LANGUAGE) -> str:
    """Datum im Format der Sprache (15.07.2026 / 15 Jul 2026)."""
    return value.strftime(raw("engine.format.date", lang))
