"""
KI-Funktionen des Dashboards: Gesprächsbericht und Chat, beides über chat.py im Projektordner.

Läuft ohne API-Key weiter: die Funktionen geben dann None bzw. eine Fehlermeldung zurück und
die Oberfläche zeigt den regelbasierten Leitfaden.
"""
from __future__ import annotations

import sys

import streamlit as st

import chat as _chat   # lädt .env
from data.twin_data import data_stamp
from i18n import t


def ai_available() -> bool:
    """True, wenn ein Anthropic- oder OpenRouter-Key gesetzt ist (siehe chat.py)."""
    return _chat.provider() is not None


@st.cache_data(show_spinner=False)
def _report(customer_id: str, lang: str, name: str, stamp: float) -> str | None:
    try:
        return _chat.prepare_report(customer_id, lang="Deutsch" if lang == "de" else "English", name=name)
    except Exception as error:  # noqa: BLE001 – Prototyp: KI-Fehler blockieren die Seite nicht
        return f"__error__:{error}"


def conversation_report(customer_id: str, lang: str, name: str) -> str | None:
    """Gecachter Gesprächsbericht; None ohne Key, Fehlertext beginnt mit __error__."""
    if not ai_available():
        return None
    return _report(customer_id, lang, name, data_stamp())


def chat_answer(customer_id: str, prompt: str, history: list[dict]) -> str:
    """Antwort auf eine Beraterfrage zum Kunden; schreibt den Verlauf fort."""
    try:
        return _chat.ask(customer_id, prompt, history=history)
    except Exception as error:  # noqa: BLE001
        # Technische Details nur ins Server-Log; der Berater bekommt einen kurzen Hinweis.
        print(f"Chat-Fehler ({customer_id}): {error}", file=sys.stderr)
        return t("chat_error")
