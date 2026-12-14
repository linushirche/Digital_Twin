"""
Bestandsvergleich: der Twin des ausgewählten Kunden im Vergleich zu allen anderen Twins.

Genutzt von der Kundendetailansicht: render_prognosis(..., GROUP_EVENT) und render_similar() in der
Ansicht Person, render_prognosis(..., GROUP_RISK) in der Ansicht Haus.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.ui import esc, icon, render_html
from data.twin_data import get_customers
from i18n import lang, t
from state import select_customer

sys.path.append(str(Path(__file__).resolve().parents[2]))
from twin_comparison import Portfolio, build_portfolio, damage_rank, nearest, percentile  # noqa: E402
from models import event_label  # noqa: E402
import texts  # noqa: E402

HIGHLIGHT = "#003781"


# Das Portfolio wird nur neu berechnet, wenn sich eine CSV in generated_demodata ändert
# (vorher: alle 10 s, bei 250 Kunden ein Dauer-Lag von 40+ s).
def _data_stamp() -> float:
    folder = Path(__file__).resolve().parents[2] / "generated_demodata"
    return max((f.stat().st_mtime for f in folder.glob("*.csv")), default=0.0)


@st.cache_data(show_spinner="Digital Twins werden berechnet …")
def _portfolio(stamp: float) -> Portfolio:
    return build_portfolio()


# Kennzahlgruppen aus twin_comparison: Gefahren gehören zum Haus-Twin, Life Events zum Person-Twin.
GROUP_RISK = "Risiko"
GROUP_EVENT = "Life Event"


def _metric_label(metric: str) -> str:
    """Kennzahl-Schlüssel (Gefahr oder Life Event aus config.toml) in der aktiven Sprache."""
    path = "engine.hazard" if metric in texts.section("engine.hazard") else "engine.forecast_event"
    return texts.label(path, metric, lang())


def _names() -> dict[str, str]:
    return {customer.id: customer.name for customer in get_customers()}


def render_prognosis(customer_id: str, group: str) -> None:
    """Kennzahlen und Balkendiagramm einer Gruppe im Vergleich zum Bestand ("Risiko" oder "Life Event")."""
    portfolio = _portfolio(_data_stamp())
    if customer_id not in portfolio.snapshots:
        st.info(t("not_specified"))
        return
    names = _names()
    metrics = [m for m, g in portfolio.metric_groups.items() if g == group]
    with st.container(key="twin_kpis"):
        _render_kpis(portfolio, customer_id, metrics, group)
    st.caption(t("twin_position_note") + " " + t("twin_compare_note", n=len(portfolio.ids)))
    st.plotly_chart(
        _position_chart(portfolio, customer_id, names[customer_id], metrics), width="stretch",
        key=f"twin_position_chart_{group}", theme=None, config={"displayModeBar": False, "scrollZoom": False},
    )


def render_similar(customer_id: str) -> None:
    """Die ähnlichsten Twins als klickbare Karten, darunter alle Vergleichswerte als Tabelle."""
    portfolio = _portfolio(_data_stamp())
    if customer_id not in portfolio.snapshots:
        st.info(t("not_specified"))
        return
    neighbors = nearest(portfolio, customer_id, k=5)
    render_html(
        f'<div class="c360-twin-section-title"><h4>{esc(t("twin_neighbors"))}</h4>'
        f'<span>{esc(t("twin_neighbor_count", n=len(neighbors)))}</span></div>'
    )
    _render_neighbors(portfolio, neighbors, _names())


def _render_kpis(portfolio: Portfolio, customer_id: str, metrics: list[str], group: str) -> None:
    snapshot = portfolio.snapshots[customer_id]
    percentiles = {m: percentile(portfolio, customer_id, m) for m in metrics}
    outlier = max(percentiles, key=percentiles.get)
    likeliest = max(metrics, key=lambda m: snapshot.metrics[m])
    first, second = st.columns(2)
    if group == GROUP_RISK:
        first.metric(
            t("twin_damage"),
            t("eur_amount", amount=texts.number(snapshot.expected_damage_eur, lang())),
            t("twin_damage_rank", rank=damage_rank(portfolio, customer_id), n=len(portfolio.ids)),
            delta_color="off",
        )
    else:
        first.metric(
            t("twin_likeliest"), _metric_label(likeliest), t("twin_likeliest_value", p=f"{snapshot.metrics[likeliest]:.0%}"),
            delta_color="off",
        )
    second.metric(
        t("twin_outlier_risk" if group == GROUP_RISK else "twin_outlier_event"), _metric_label(outlier),
        t("twin_outlier_value", p=percentiles[outlier]), delta_color="off",
    )


def _position_chart(portfolio: Portfolio, customer_id: str, customer_name: str, metrics: list[str]) -> go.Figure:
    mine = [portfolio.snapshots[customer_id].metrics[m] * 100 for m in metrics]
    average = [float(np.mean(portfolio.values(m))) * 100 for m in metrics]
    ranks = [percentile(portfolio, customer_id, m) for m in metrics]
    labels = [_metric_label(m) for m in metrics]
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            y=labels, x=average, orientation="h",
            marker={"color": "#B7C7DA", "cornerradius": 4},
            text=[f"{v:.1f} %" for v in average], textposition="outside",
            textfont={"color": "#5B6B82", "size": 11}, cliponaxis=False,
            hovertemplate="%{y}<br>" + t("twin_average") + ": %{x:.1f} %<extra></extra>",
            name=t("twin_average"),
        )
    )
    figure.add_trace(
        go.Bar(
            y=labels, x=mine, orientation="h",
            marker={"color": HIGHLIGHT, "cornerradius": 4},
            text=[f"<b>{v:.1f} %</b>" for v in mine], textposition="outside", cliponaxis=False,
            textfont={"color": HIGHLIGHT, "size": 12},
            customdata=ranks,
            hovertemplate=(
                "%{y}<br>" + customer_name + ": %{x:.1f} %<br>" + customer_id + "<br>"
                + t("twin_outlier_value", p="%{customdata}") + "<extra></extra>"
            ),
            name=customer_name,
        )
    )
    figure.update_layout(
        barmode="group", bargap=0.35, bargroupgap=0.08,
        height=90 + 58 * len(metrics),
        margin={"l": 10, "r": 45, "t": 40, "b": 30},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0, "traceorder": "reversed", "font": {"size": 11}},
        font={"family": "Inter, sans-serif", "color": "#1E293B", "size": 12},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    figure.update_xaxes(
        ticksuffix=" %", range=[0, max(mine + average) * 1.35 or 1],
        showgrid=True, gridcolor="#DCE4EF", zeroline=False, fixedrange=True, tickfont={"size": 10},
    )
    figure.update_yaxes(autorange="reversed", tickfont={"size": 11}, fixedrange=True, automargin=True)
    return figure


def _render_neighbors(portfolio: Portfolio, neighbors: list[tuple[str, float]], names: dict[str, str]) -> None:
    if not neighbors:
        st.info(t("not_specified"))
        return
    for start in range(0, len(neighbors), 2):
        columns = st.columns(2, gap="small")
        for column, (neighbor_id, similarity) in zip(columns, neighbors[start:start + 2]):
            snapshot = portfolio.snapshots[neighbor_id]
            rank = next(index for index, entry in enumerate(neighbors, start=1) if entry[0] == neighbor_id)
            initials = "".join(part[0] for part in names[neighbor_id].split()[:2])
            with column.container(key=f"twin_neighbor_{neighbor_id}"):
                render_html(
                    f'<div class="c360-twin-neighbor{" is-closest" if rank == 1 else ""}">'
                    f'<div class="c360-twin-neighbor-top"><span class="c360-twin-initials">{esc(initials)}</span>'
                    f'<div class="c360-twin-person"><strong>{esc(names[neighbor_id])}</strong>'
                    f'<small>{esc(neighbor_id)}</small></div>'
                    f'<span class="c360-twin-match"><strong>{similarity:.0%}</strong>'
                    f'<small>{esc(t("twin_similarity"))}</small></span></div>'
                    f'<meter class="c360-twin-meter" min="0" max="1" value="{similarity:.4f}" '
                    f'aria-label="{esc(t("twin_similarity"))}">{similarity:.0%}</meter>'
                    f'<div class="c360-twin-facts"><span>{icon("map_pin", "c360-icon c360-icon-xs")}'
                    f'{esc(snapshot.city or t("not_specified"))}</span><span>{esc(snapshot.age_group)} '
                    f'{esc(t("twin_years"))}</span></div>'
                    f'<div class="c360-twin-housing">{esc(texts.label('data.building', snapshot.building_type, lang()))}</div>'
                    f'<div class="c360-twin-neighbor-footer"><span>{esc(t("twin_open_profile"))}</span>'
                    f'{icon("chevron_right", "c360-icon c360-icon-sm")}</div></div>'
                )
                st.button(
                    t("twin_open", name=names[neighbor_id]), key=f"twin_open_{neighbor_id}",
                    help=t("twin_open", name=names[neighbor_id]),
                    on_click=select_customer, args=(neighbor_id,), width="stretch",
                )
    metrics = list(portfolio.metric_groups)
    rows = []
    for neighbor_id, similarity in neighbors:
        snapshot = portfolio.snapshots[neighbor_id]
        rows.append(
            {
                t("twin_col_customer"): names[neighbor_id],
                "ID": neighbor_id,
                t("twin_col_similarity"): f"{similarity:.0%}",
                t("twin_col_city"): snapshot.city or "–",
                t("twin_col_age"): snapshot.age_group,
                t("twin_col_building"): texts.label("data.building", snapshot.building_type, lang()),
                t("twin_col_events"): ", ".join(event_label(e, lang()) for e in snapshot.life_events) or "–",
                t("twin_col_top"): (texts.label("engine.product", snapshot.top_recommendation, lang())
                                    if snapshot.top_recommendation else "–"),
                **{_metric_label(m): f"{snapshot.metrics[m]:.0%}" for m in metrics},
            }
        )
    with st.expander(t("twin_comparison_details"), icon=":material/table_chart:"):
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
