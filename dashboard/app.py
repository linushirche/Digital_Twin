"""
Customer 360 – Beratungscockpit für Versicherungsberater (Streamlit-Prototyp).

Start:  streamlit run app.py   (im Ordner dashboard/)

Aufbau:
    data/twin_data.py              Kundendaten aus den Digital Twins (Quelle: data_loader)
    data/view_models.py            Datenmodell der Oberfläche (Dataclasses, Kategorien, Status)
    state.py                       st.session_state und Klick-Callbacks
    components/layout.py           CSS, Navigation, Kopfbereich
    components/customer_list.py    priorisierte Kundenliste
    components/customer_detail.py  Detailansicht: nächster Schritt, Twin-Ansichten Personen-Twin | Wohn-Twin
    components/coverage_detail.py  Versicherungsdetailseite mit Prognosen und Empfehlung
    styles/dashboard.css           Design-Tokens und Layout
"""
from pathlib import Path

import streamlit as st

from components.coverage_detail import render_coverage_page
from components.customer_detail import render_customer_detail
from components.customer_list import render_customer_list
from components.layout import load_css, render_header, render_sidebar
from components.region_view import render_region_view
from data.twin_data import get_customers, prioritized_demo_customers
from data.view_models import ADVISOR
from i18n import t
from state import VIEW_COVERAGE, init_session_state

# 1. Seitenkonfiguration: breites Dashboard-Layout, Sidebar dauerhaft geöffnet.
st.set_page_config(
    page_title="Customer 360 – Übersicht",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state=300,   # Startbreite in px; breiter wird sie nur beim Tippen im Chat (dashboard.css)
)

# 2. Zentrales CSS mit Design-Tokens laden (Farben, Karten, Klick-Overlays).
load_css(Path(__file__).parent / "styles" / "dashboard.css")

if st.session_state.get("region_fullscreen") and st.session_state.get("selected_customer_id"):
    with st.container(key="region_presentation"):
        render_region_view(st.session_state.selected_customer_id, fullscreen=True)
    st.stop()

# 3. Kunden aus ihren Digital Twins laden; die Liste ist bereits fachlich priorisiert.
customers = get_customers()
# Demo: nur die wichtigsten Kunden auflisten; Auswahl und Twin-Vergleich nutzen weiter alle.
PRIORITY_LIST_SIZE = 5
prioritized_customers = prioritized_demo_customers(customers, limit=PRIORITY_LIST_SIZE)

# 4. Sitzungszustand initialisieren; beim Start ist noch kein Kunde ausgewählt.
init_session_state()
selected_customer = next(
    (c for c in customers if c.id == st.session_state.selected_customer_id), None
)
selected_coverage = next(
    (c for c in selected_customer.coverages if c.key == st.session_state.selected_coverage), None
) if selected_customer else None

# 5. Kurze Bestätigungen aus Callbacks (z. B. „Erinnerung gesetzt“) einmalig anzeigen.
if st.session_state.pending_toast:
    st.toast(t(st.session_state.pending_toast), icon="✅")
    st.session_state.pending_toast = None

# 6a. Versicherungsdetailseite, wenn eine Versicherung angeklickt wurde.
if st.session_state.view == VIEW_COVERAGE and selected_coverage is not None:
    render_sidebar(prioritized_customers, selected_customer.id)
    render_coverage_page(selected_customer, selected_coverage, ADVISOR)

# 6b. Noch kein Kunde gewählt: priorisierte Kunden in voller Breite, der Berater wählt einen aus.
elif selected_customer is None:
    render_sidebar(prioritized_customers)
    render_header(ADVISOR, open_customers=len(prioritized_customers))
    with st.container(key="workspace"):
        render_customer_list(prioritized_customers)

# 6c. Kunde gewählt: Kundenliste kompakt in der Sidebar, die Details nutzen die volle Breite.
else:
    render_sidebar(prioritized_customers, selected_customer.id)
    render_header(ADVISOR, open_customers=len(prioritized_customers), customer_name=selected_customer.name)
    with st.container(key="workspace"):
        render_customer_detail(selected_customer)
