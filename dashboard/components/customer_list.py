"""
Priorisierte Kundenliste: ohne Auswahl als Karten in voller Breite, mit Auswahl als Baum unter „Übersicht“ in der Sidebar.

Jede Karte besteht aus HTML für die Optik und einem unsichtbaren Streamlit-Button,
der per CSS über die gesamte Karte gelegt wird. So ist die ganze Karte klickbar
und die Auswahl läuft trotzdem über st.session_state.
"""
from __future__ import annotations

import streamlit as st

from components.ui import category_class, esc, icon, render_html
from data.view_models import CATEGORIES, Customer
from i18n import t
from state import select_customer


# Übersicht ohne Auswahl: alle priorisierten Kunden als Karten in voller Breite.
def render_customer_list(customers: list[Customer]) -> None:
    """Zeigt die bereits sortierte Kundenliste mit Begründung; ein Klick öffnet den Kunden."""
    with st.container(key="panel_list_full"):
        render_html(
            f'<div class="c360-panel-title c360-list-heading" role="heading" aria-level="2">'
            f'{t("prioritized_customers")}<span class="c360-count">{len(customers)}</span></div>'
        )
        st.caption(t("pick_customer_hint"))
        with st.container(key="customer_queue_full"):
            for rank, customer in enumerate(customers, start=1):
                render_customer_card(customer, rank, False)


# Kunde gewählt: dieselbe Reihenfolge als eingerückter Baum unter „Übersicht“ in der Sidebar.
def render_sidebar_queue(customers: list[Customer], selected_id: str) -> None:
    """Kundenbaum für die Sidebar (├ / └); der Inhaltsbereich bleibt dadurch voll breit."""
    with st.container(key="sidebar_list"):
        # Wird zum Kunden gechattet, schrumpft der Baum auf den aktiven Kunden: der Chat bekommt den Platz.
        chatting = bool(st.session_state.get("chat", {}).get(selected_id))
        compact = chatting and not st.session_state.get("queue_expanded", False)
        shown = [c for c in customers if not compact or c.id == selected_id]
        with st.container(key="sidebar_queue"):
            for position, customer in enumerate(shown):
                render_tree_item(customer, customer.id == selected_id, last=position == len(shown) - 1)
        if chatting:
            st.button(t("queue_more", n=len(customers) - 1) if compact else t("queue_less"),
                      icon=":material/expand_more:" if compact else ":material/expand_less:",
                      key="queue_toggle", type="tertiary", on_click=_toggle_queue)


# Ein Eintrag im Kundenbaum: Verbindungslinie, Kategorie-Punkt, Name; ein Klick wählt den Kunden.
def render_tree_item(customer: Customer, is_selected: bool, last: bool) -> None:
    """Rendert eine Baumzeile; der unsichtbare Button darüber wählt den Kunden über select_customer aus."""
    category = CATEGORIES[customer.category]
    classes = category_class(customer.category) + (" is-selected" if is_selected else "") + (" is-last" if last else "")
    current = ' aria-current="page"' if is_selected else ""
    with st.container(key=f"custcard_{customer.id}"):
        render_html(
            f'<div class="c360-tree-item {classes}" title="{esc(category.label)}"{current}>'
            f'<span class="c360-tree-label"><span class="c360-cat-dot" aria-hidden="true"></span>'
            f'<span class="c360-tree-name">{esc(customer.name)}</span></span></div>'
        )
        st.button(t("open_customer", name=customer.name), key=f"custpick_{customer.id}",
                  on_click=select_customer, args=(customer.id,))


def _toggle_queue() -> None:
    """Klappt die kompakte Kundenliste in der Sidebar auf oder zu."""
    st.session_state.queue_expanded = not st.session_state.get("queue_expanded", False)


# Eine einzelne, anklickbare Kundenkarte mit Rang, Kategorie, Frist und (nicht kompakt) Begründung.
def render_customer_card(customer: Customer, rank: int, is_selected: bool) -> None:
    """Rendert eine Kundenkarte; ein Klick wählt den Kunden über select_customer aus."""
    category = CATEGORIES[customer.category]
    selected_class = " is-selected" if is_selected else ""
    with st.container(key=f"custcard_{customer.id}"):
        render_html(
            f"""
            <div class="c360-cust-card {category_class(customer.category)}{selected_class}">
                <div class="c360-cust-top">
                    <span class="c360-rank" aria-label="{t("rank", n=rank)}">{rank}</span>
                    <span class="c360-cust-name">{esc(customer.name)}<small class="c360-customer-id">{esc(customer.id)}</small></span>
                    {icon("chevron_right", "c360-icon c360-chevron")}
                </div>
                <div class="c360-cust-body">
                    <span class="c360-icon-circle">{icon(customer.topic_icon)}</span>
                    <div>
                        <div class="c360-tags">
                            <span class="c360-tag">{esc(category.label)}</span>
                            <span class="c360-due">{esc(customer.urgency)}</span>
                        </div>
                        <div class="c360-reason">{esc(customer.reason)}</div>
                    </div>
                </div>
            </div>
            """
        )
        st.button(
            t("open_customer", name=customer.name),
            key=f"custpick_{customer.id}",
            on_click=select_customer,
            args=(customer.id,),
        )
