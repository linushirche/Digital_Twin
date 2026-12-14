"""
Seitenrahmen des Dashboards: zentrales CSS, linke Navigation mit Sprachumschalter
und Kopfbereich.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st

from components.ui import esc, icon, render_html
from components.ai import ai_available, chat_answer
from data.twin_data import get_customer
from i18n import t
from components.customer_list import render_sidebar_queue
from data.view_models import Customer
from state import clear_customer, toggle_language


# Lädt die zentrale CSS-Datei und bindet sie einmal pro Rerun in die Seite ein.
# Alle Farben und Abstände stehen als Design-Tokens in styles/dashboard.css.
def load_css(css_path: Path) -> None:
    """Liest die CSS-Datei ein und fügt sie als <style>-Block in die Seite ein."""
    css = css_path.read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    st.html(REFLOW_SCRIPT, unsafe_allow_javascript=True)


# Geht die Sidebar beim Tippen im Chat auf (CSS :focus in dashboard.css), wird der Hauptbereich kurz ausgeblendet,
# damit man dort das Umbrechen während der Breitenänderung (0,55 s) nicht sieht. Die Sidebar bleibt sichtbar.
REFLOW_SCRIPT = """<script>
(() => {
  if (window.c360Reflow) return;
  window.c360Reflow = true;
  let wide = false, timer;
  const check = () => {
    const now = !!document.querySelector('.st-key-sidebar_chat textarea:focus');
    if (now === wide) return;
    wide = now;
    document.body.classList.add('c360-reflowing');
    clearTimeout(timer);
    timer = setTimeout(() => document.body.classList.remove('c360-reflowing'), 700);
  };
  document.addEventListener('focusin', () => setTimeout(check, 0));
  document.addEventListener('focusout', () => setTimeout(check, 0));
})();
</script>"""


# Wort-Bild-Marke wie im Kundenportal (kein offizielles Allianz-Logo).
def logo_html() -> str:
    """Gibt die Marke „Allianz Digital Twin“ mit Untertitel für das Beratercockpit zurück."""
    mark = (
        '<svg class="c360-logo-mark" viewBox="0 0 40 40" aria-hidden="true">'
        '<rect width="40" height="40" rx="11" fill="#003781"/>'
        '<circle cx="16" cy="20" r="8.5" fill="none" stroke="#fff" stroke-width="3"/>'
        '<circle cx="24" cy="20" r="8.5" fill="none" stroke="#7FC4FD" stroke-width="3"/></svg>'
    )
    return (
        f'<div class="c360-logo">{mark}<div><span class="c360-logo-word">Allianz <b>Digital Twin</b></span>'
        f'<span class="c360-logo-sub">{t("logo_sub")}</span></div></div>'
    )


# Zeichnet die schmale Navigation in der Streamlit-Sidebar, hebt den aktiven Bereich
# hervor und zeigt darunter den Sprachumschalter Deutsch/Englisch.
def render_sidebar(queue: list[Customer], selected_id: str | None = None) -> None:
    """Rendert die linke Navigation: „Übersicht“ (führt zur Kundenliste) und, sobald ein Kunde gewählt ist,
    die priorisierten Kunden als eingerückter Baum darunter. Danach Chat und Sprachumschalter."""
    with st.sidebar:
        render_html(logo_html())
        state = "" if selected_id else ' is-active" aria-current="page'
        with st.container(key="nav_home"):
            render_html(f'<nav class="c360-nav" aria-label="{t("nav_aria")}"><div class="c360-nav-item{state}">'
                        f'{icon("home")}<span>{t("nav_overview")}</span>'
                        f'<span class="c360-count">{len(queue)}</span></div></nav>')
            st.button(t("nav_overview"), key="navpick_home", on_click=clear_customer)
        if selected_id:
            render_sidebar_queue(queue, selected_id)
        # Chat füllt den Rest der Sidebar; der Sprachumschalter ist unten angeheftet (Layout in dashboard.css).
        render_chat()
        # Der Button zeigt immer die Zielsprache an, z. B. „English“, solange Deutsch aktiv ist.
        st.button(
            t("lang_switch"),
            key="lang_toggle",
            icon=":material/translate:",
            help=t("lang_switch_help"),
            on_click=toggle_language,
        )
    with st.container(key="mobile_header"):
        brand, language = st.columns([4, 1], vertical_alignment="center")
        with brand:
            render_html(logo_html())
        with language:
            st.button(
                t("lang_switch"), key="mobile_lang_toggle", icon=":material/translate:",
                help=t("lang_switch_help"), on_click=toggle_language,
            )


# Kleiner Chat zum ausgewählten Kunden in der Sidebar. Verlauf je Kunde in st.session_state.chat.
def render_chat() -> None:
    """Fragen an den Digital Twin des ausgewählten Kunden, beantwortet von Claude über chat.py."""
    customer_id = st.session_state.get("selected_customer_id")
    if not customer_id:
        return
    customer = get_customer(customer_id)
    with st.container(key="sidebar_chat"):
        render_html(f'<div class="c360-panel-title" role="heading" aria-level="2">'
                    f'{esc(t("chat_title", name=customer.name if customer else t("not_specified")))}</div>')
        if not ai_available():
            st.caption(t("ai_no_key"))
            return
        _chat_body(customer_id)


def _chat_body(customer_id: str) -> None:
    """Verlauf (füllt die Sidebar nach unten auf, scrollt selbst) und Eingabefeld darunter."""
    history = st.session_state.setdefault("chat", {}).setdefault(customer_id, [])
    with st.container(key="chat_log"):
        if not history:
            # Beispielfragen nur, solange im Chat getippt wird (Sichtbarkeit per CSS über :focus)
            with st.container(key="chat_hint"):
                st.caption(t("chat_hint"))
        # Umgekehrt gerendert, per CSS (column-reverse) wieder richtig herum: so steht die neueste Nachricht unten
        # im Blick, ohne dass man den Verlauf erst nach unten scrollen muss.
        for message in reversed(history[-8:]):
            with st.chat_message("user" if message["role"] == "user" else "assistant"):
                st.markdown(message["content"])
    prompt = st.chat_input(t("chat_placeholder"), key="chat_input")
    if prompt:
        before = len(history)
        with st.spinner(t("chat_thinking")):
            answer = chat_answer(customer_id, prompt, history)   # schreibt Frage und Antwort in history
        if len(history) == before:   # Fehler (z. B. kein Netz): Frage und Hinweis trotzdem im Verlauf zeigen
            history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}]
        st.session_state.queue_expanded = False   # nach einer Frage wieder kompakt: der Chat hat Vorrang
        st.rerun()


# Wählt die Begrüßung passend zur Tageszeit.
def _greeting() -> str:
    """Gibt die Begrüßung für Morgen, Tag oder Abend in der aktiven Sprache zurück."""
    hour = datetime.now().hour
    if hour < 11:
        return t("greeting_morning")
    if hour < 18:
        return t("greeting_day")
    return t("greeting_evening")


# Kopfbereich mit Begrüßung, Anzahl offener Kunden, Benachrichtigungen und Benutzer.
def render_header(advisor: dict[str, str], open_customers: int, customer_name: str | None = None) -> None:
    """Rendert Pfad und Benutzerbereich; auf der Übersicht (ohne customer_name) zusätzlich die Begrüßung."""
    name = esc(advisor["first_name"])
    subline = t("subline_one") if open_customers == 1 else t("subline_many", n=open_customers)
    crumb = esc(t("workspace_label")) if not customer_name else (
        f'{t("nav_customers")} / <span class="is-current" aria-current="page">{esc(customer_name)}</span>'
    )
    with st.container(key="advisor_topbar"):
        render_html(
            f'<div class="c360-advisor-topbar"><span class="c360-workspace-label">'
            f'{crumb}</span>{header_actions_html(advisor)}</div>'
        )
    if customer_name:
        return
    render_html(
        f"""
        <div class="c360-header">
            <span class="c360-page-icon">{icon("users")}</span>
            <div>
                <div class="c360-greeting" role="heading" aria-level="1">{_greeting()}, {name}</div>
                <div class="c360-subline">{subline}</div>
            </div>
        </div>
        """
    )


# Benachrichtigungen und Benutzerbereich oben rechts; wird von Übersicht und Detailseite genutzt.
def header_actions_html(advisor: dict[str, str]) -> str:
    """Gibt die Beraterkennung im Kopfbereich zurück."""
    return (
        f'<div class="c360-header-actions">'
        f'<span class="c360-user"><span class="c360-user-avatar">{icon("user")}</span>'
        f'<span>{esc(advisor["first_name"])}<small>{t("advisor_role")}</small></span></span>'
        f"</div>"
    )
