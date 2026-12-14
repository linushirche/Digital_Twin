"""
Mehrsprachigkeit (Deutsch / Englisch) im Dashboard.

Alle Texte stehen in texts.toml im Projektordner (beide Sprachen nebeneinander); dieses Modul wählt nur die
aktive Sprache aus st.session_state.lang (Umschalter in der Navigation).

- t(key, **werte):  fester Oberflächentext aus [ui] in texts.toml
- tr(begriff):      fester Einzelbegriff aus [glossary] (z. B. Status "Geschützt"); Sätze mit Zahlen kommen
                    nie hierher, sondern als Vorlage mit Schlüssel
- lang():           aktive Sprache, für Daten, die je Sprache gebaut werden (Kunden, Engine)
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.append(str(Path(__file__).resolve().parents[1]))   # texts.py liegt im Projektordner
import texts  # noqa: E402

LANGUAGES = texts.LANGUAGES


def current_language() -> str:
    """Gibt den Sprachcode der Sitzung zurück ("de" oder "en"); vor der Initialisierung gilt Deutsch."""
    return st.session_state.get("lang", LANGUAGES[0])


lang = current_language


def t(key: str, **values: object) -> str:
    """Oberflächentext zum Schlüssel in der aktiven Sprache, Platzhalter gefüllt."""
    return texts.text(f"ui.{key}", current_language(), **values)


def tr(term: str) -> str:
    """Fester Einzelbegriff in der aktiven Sprache (Glossar); unbekannte Begriffe bleiben unverändert."""
    return texts.glossary(term, current_language())
