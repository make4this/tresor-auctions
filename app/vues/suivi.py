"""Page « Live track record » : chaque prévision figée face au résultat publié."""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor.formats import en

ui.page_header(
    "Live track record",
    "Forecasts frozen before each auction, against the published result.",
)

tracking = ui.parquet("live_tracking.parquet")
counts = ad.live_summary(tracking)
st.markdown(
    ui.panel(
        "Tracking so far",
        ui.stats(
            [
                (en(counts["suivies"], 0), "auctions tracked"),
                (en(counts["realisees"], 0), "results in"),
                (en(counts["en_attente"], 0), "waiting"),
                (en(counts["sans_resultat"], 0), "no result"),
            ]
        ),
        guide=[
            "<b>Tracked</b>: auctions with a forecast frozen on auction day.",
            "<b>Results in</b>: the Treasury has published the result.",
            "<b>Waiting</b>: the auction has not taken place yet, or its result is not"
            " collected yet (evening update).",
            "<b>No result</b>: date passed without a result: auction moved or cancelled, or"
            " result not collected yet.",
        ],
    ),
    unsafe_allow_html=True,
)

target = st.segmented_control(
    "Measure", list(ad.TARGET_LABELS), default="btc", format_func=ad.TARGET_LABELS.get,
    required=True,
) or "btc"  # fmt: skip
scale = 100 if target in ("dealer_share", "indirect_share") else 1
unit = " (%)" if scale == 100 else (" (bp)" if target == "tail_bp" else "")
done = ad.live_results(tracking, target)


def shown(value: float, sign: bool = False) -> str:
    return ad.format_target(value, target, sign=sign)


def family_panel(live: pd.DataFrame) -> str:
    """Le bilan de chaque famille, égalités à part."""
    table = ad.live_record(live)
    lines = [
        [
            f"<b>{escape(ad.FAMILY_LABELS[row.family])}</b>",
            en(row.wins, 0),
            en(row.losses, 0),
            en(row.ties, 0),
            ui.signed_number(row.gain * 100, 0, "%"),
        ]
        for row in table.itertuples()
    ]
    few = [
        f"{ad.FAMILY_LABELS[row.family]}: only {row.auctions} auctions, too few to judge."
        for row in table.itertuples()
        if row.auctions < 20
    ]
    return ui.panel(
        "Live results by type",
        ui.table(
            ["Securities", "Forecast closer", "Usual closer", "Ties", "Errors avoided"],
            lines,
            right={1, 2, 3, 4},
        ),
        escape(" ".join(few)),
        [
            "<b>Closer</b>: which of the two landed nearer the result, on the errors as shown"
            " (2 decimals); equal errors are a tie.",
            "<b>Errors avoided</b>: how much smaller the forecast's squared errors are than the"
            " usual level's.",
        ],
    )


LAST = 15  # résultats montrés dans le graphique des écarts
ENOUGH = 20  # résultats nécessaires pour tracer un gain cumulé


def error_chart(rows: pd.DataFrame, decimals: int) -> go.Figure:
    """Écart absolu au résultat, de la prévision et du niveau habituel, enchère par enchère."""
    figure = go.Figure()
    places = list(range(len(rows)))
    mine, usual = rows["error"].abs() * scale, rows["bench_error"].abs() * scale
    colours = {ad.FORECAST: ui.UP, ad.LAST3: ui.ALERT, ad.TIE: ui.MUTED}
    verdicts = [ad.closer(a, b, decimals) for a, b in zip(mine, usual, strict=True)]
    for verdict, colour in colours.items():  # une seule courbe par couleur, avec des coupures
        xs, ys = [], []
        for y, a, b, kind in zip(places, mine, usual, verdicts, strict=True):
            if kind == verdict:
                xs += [a, b, None]
                ys += [y, y, None]
        if xs:
            figure.add_scatter(x=xs, y=ys, mode="lines", showlegend=False, hoverinfo="skip",
                               line={"color": colour, "width": 3})  # fmt: skip
    for values, name, symbol, colour in (
        (usual, "Usual level", "circle", ui.MUTED),
        (mine, "Forecast", "diamond", ui.SERIES[0]),
    ):
        figure.add_scatter(
            x=values, y=places, mode="markers", name=name,
            marker={"symbol": symbol, "size": 11, "color": colour,
                    "line": {"color": ui.CARD, "width": 1.5}},
            hovertemplate=f"{name} off by %{{x:.{decimals}f}}<extra></extra>",
        )  # fmt: skip
    labels = [
        f"{day:%b} {day.day}  <b>{escape(ad.MATURITY_LABELS.get(bucket, bucket))}</b>"
        for day, bucket in zip(rows["auction_date"], rows["maturity_bucket"], strict=True)
    ]
    figure.update_yaxes(tickvals=places, ticktext=labels, zeroline=False)
    figure.update_xaxes(title=f"Distance from the result{unit}", rangemode="tozero")
    figure.update_layout(showlegend=True)
    return figure


def gain_curves(live: pd.DataFrame) -> tuple[dict[str, pd.Series], list[str]]:
    """Gain cumulé par famille, une valeur par date ; et les familles trop peu fournies."""
    curves, few = {}, []
    for family, label in ad.FAMILY_LABELS.items():
        part = live[live["family"] == family]
        if len(part) < ENOUGH:
            few.append(f"{label}, {len(part)} auctions so far")
            continue
        usual = part["bench_error"] ** 2
        saved = (usual - part["error"] ** 2).groupby(part["auction_date"]).sum().cumsum()
        curves[family] = saved / usual.sum() * 100
    return curves, few


def gain_chart(curves: dict[str, pd.Series]) -> go.Figure:
    figure = go.Figure()
    for family, colour in zip(ad.FAMILY_LABELS, ui.SERIES, strict=False):
        if family in curves:
            figure.add_scatter(
                x=curves[family].index, y=curves[family], mode="lines+markers",
                name=ad.FAMILY_LABELS[family], line={"color": colour, "width": 2, "shape": "hv"},
                hovertemplate="%{x|%b %d}: %{y:.0f}%<extra></extra>",
            )  # fmt: skip
    figure.add_hline(y=0, line={"color": ui.MUTED, "width": 1})
    figure.update_yaxes(ticksuffix="%")
    figure.update_xaxes(nticks=5, tickangle=0)
    figure.update_layout(showlegend=True)
    return figure


CLOSER_TAGS = {
    ad.FORECAST: '<span class="tr-tag tr-strong">Forecast</span>',
    ad.LAST3: '<span class="tr-tag tr-normal">Usual</span>',
    ad.TIE: '<span class="tr-tag tr-normal">Tie</span>',
}

if done.empty:
    if counts["realisees"]:
        message = "Some auctions have taken place, but no result is published for this measure."
    else:
        pending = tracking[
            (tracking["model"] == "moyenne_5") & (tracking["status"] == "en_attente")
        ]
        first = pending["auction_date"].min()
        when = f" ({ui.date_en(first)})" if pd.notna(first) else ""
        message = (
            f"No tracked auction has taken place yet. Results will appear here after the first"
            f" one{when}, with the evening update. The tests below (For experts) show the same"
            " comparison over 2014-2026."
        )
    st.markdown(
        ui.panel("Results", f'<div class="tr-panel-note">{escape(message)}</div>'),
        unsafe_allow_html=True,
    )
else:
    if target == "btc":
        st.markdown(family_panel(done), unsafe_allow_html=True)
    decimals = 2 if target == "btc" else 1  # précision affichée (parts en %, tail en bp)
    left, right = st.columns(2)
    with (
        left,
        ui.box(
            "live_errors",
            f"Who landed closer, last {min(len(done), LAST)} results",
            [
                "One line per auction, newest on top: how far each number was from the published"
                " result. Closer to 0 is better.",
                "<b>Diamond</b>: the forecast. <b>Circle</b>: the usual level.",
                "<b>Green line</b>: the forecast was closer. <b>Red</b>: the usual level.",
            ],
        ),
    ):
        ui.chart(error_chart(done.tail(LAST), decimals), height=460)
    with (
        right,
        ui.box(
            "live_gain",
            "Errors avoided since the start",
            [
                "Running total of how much smaller the forecast's squared errors are than those of"
                " the usual level, as a share of the latter.",
                "Above 0, the forecast does better so far.",
                f"A line appears once a type has {ENOUGH} results: fewer say little.",
            ],
        ),
    ):
        curves, few = gain_curves(done)
        if curves:
            ui.chart(gain_chart(curves), height=430)
        if few:
            ui.small(escape(f"{'; '.join(few)}: too few to chart."))

    newest = ui.with_grades(done.iloc[::-1])  # les plus récentes d'abord
    winners = [
        ad.closer(e * scale, b * scale, decimals)
        for e, b in zip(newest["error"], newest["bench_error"], strict=True)
    ]
    rows = [
        [
            escape(ui.date_en(row.auction_date)),
            f"<b>{escape(ad.MATURITY_LABELS.get(row.maturity_bucket, row.maturity_bucket))}</b>",
            shown(row.pred),
            shown(row.bench_mean3),
            shown(row.actual),
            shown(row.error, sign=True),
            shown(row.bench_error, sign=True),
            CLOSER_TAGS[winner],
            ui.grade_tag(row.grade),
        ]
        for row, winner in zip(newest.itertuples(), winners, strict=True)
    ]
    wins, ties = winners.count(ad.FORECAST), winners.count(ad.TIE)
    st.expander("Every live result").markdown(
        ui.panel(
            "Results",
            ui.table(
                [
                    "Date",
                    "Auction",
                    "Forecast",
                    "Usual",
                    "Actual",
                    "Forecast error",
                    "Usual error",
                    "Closer",
                    "Demand grade",
                ],
                rows,
                right={2, 3, 4, 5, 6},
                scroll=True,
            ),  # fmt: skip
            f"The forecast was closer to the result than the last-3 average for {en(wins, 0)} of"
            f" {en(len(rows), 0)} auctions, with {en(ties, 0)} ties.",
            [
                "<b>Error</b> = actual − forecast (or actual − last-3 average).",
                "<b>Closer</b>: which of the two landed nearer the published result.",
                ui.GRADE_GUIDE,
            ],
        ),
        unsafe_allow_html=True,
    )

waiting = tracking[(tracking["model"] == "moyenne_5") & (tracking["status"] != "realisee")]
waiting = waiting[waiting["target"] == target].sort_values("auction_date")
if not waiting.empty:
    status = {"en_attente": "waiting", "sans_resultat": "no result"}
    rows = [
        [
            escape(ui.date_en(row.auction_date)),
            f"<b>{escape(ad.MATURITY_LABELS.get(row.maturity_bucket, row.maturity_bucket))}</b>",
            shown(row.pred),
            shown(row.bench_mean3),
            escape(status.get(row.status, str(row.status))),
            escape(ui.date_en(row.predicted_at.tz_convert("America/New_York"))),
        ]
        for row in waiting.itertuples()
    ]
    st.expander("Waiting for a result").markdown(
        ui.panel(
            "Waiting for a result",
            ui.table(
                ["Date", "Auction", "Forecast", "Usual", "Status", "Forecast made on"],
                rows,
                right={2, 3},
                scroll=True,
            ),  # fmt: skip
        ),
        unsafe_allow_html=True,
    )
