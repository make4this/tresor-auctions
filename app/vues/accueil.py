"""Page d'accueil : tableau de bord en panneaux (enchères à venir, lecture d'une enchère,
demande attendue, taux du jour, fiabilité des modèles, sources, résultats clés).

Chaque panneau a une courte aide « How to read », ouverte au clic sur son titre. Tous les
chiffres sont lus dans les fichiers de data/, comme sur les autres pages.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor import cards, drivers, pixels
from tresor.config import SIGNAL_THRESHOLD
from tresor.formats import en

PERIODS = {"6M": 6, "1Y": 12, "3Y": 36, "All": None}  # en mois
# Vue par défaut : 6 mois pour les bills (une enchère par semaine), 3 ans pour les coupons.
DEFAULT_PERIOD = {"bill": "6M", "nominal_coupon": "3Y"}
THRESHOLD = en(SIGNAL_THRESHOLD, 2)
FORECAST_COLOURS = {ad.WEAK: ui.ALERT, ad.STRONG: ui.UP, ad.NORMAL: ui.MUTED}

GUIDES = {
    "upcoming": ui.upcoming_guide(),
    "focus": [
        "<b>Why this forecast?</b> The path from the usual level to the forecast. <b>Recent"
        " results</b>: after an unusual auction, the models expect a return toward normal."
        " <b>Size and date</b>: what is for sale. <b>Markets</b>: yields, volatility, liquidity.",
        "<b>Past auctions</b>: the 3 dots are the last 3, the dashed line their average, the"
        " diamond the forecast with its likely range.",
    ],
}

log = ui.parquet("predictions_log.parquet")
auctions = ui.parquet("auctions.parquet", folder="clean")
backtest = ui.parquet("backtest_predictions.parquet")
upcoming = ad.upcoming_table(log, auctions, ui.today_new_york(), widths=ui.range_widths())
upcoming = ad.add_chances(upcoming, backtest, ui.today_new_york())
record = ad.signal_track_record(backtest)

# --- En une phrase : ce que fait le site -----------------------------------------------------
st.markdown(
    '<div class="tr-welcome"><div class="tr-welcome-text">'
    "Will the next US Treasury auctions draw more or fewer bids than usual?"
    "</div></div>",
    unsafe_allow_html=True,
)

# --- L'essentiel en 2 secondes : la prochaine enchère et la demande attendue ------------------
hero, chart = st.columns([1, 1.8], gap="medium")
with hero:
    if upcoming.empty:
        st.markdown(
            '<div class="tr-hero"><div class="tr-kicker">Next auction</div>'
            '<div class="tr-line">No bill, note or bond auction has been announced yet.'
            "</div></div>",
            unsafe_allow_html=True,
        )
    else:
        first = upcoming.iloc[0]
        soon = escape(cards.when(first["auction_date"], ui.today_new_york()))
        counts = ad.demand_counts(upcoming)
        family = ad.FAMILY_LABELS[first["family"]].lower()
        size = ad.amount(first["offering_amt"], bool(first["offering_estimated"]))
        st.markdown(
            f'<div class="tr-hero tr-with-sprite">{pixels.auctioneer(4)}'
            f'<div class="tr-kicker">Next auction · {soon}</div>'
            f'<div class="tr-when">{escape(ui.date_en(first["auction_date"], year=False))}</div>'
            f'<div class="tr-what">{escape(first["title"])} · {escape(family)} · {escape(size)}'
            f"</div>{ui.chance_row(first['chance_below'])}"
            f'<div class="tr-line">Forecast <b>{en(first["pred_btc"], 2)}</b> bids per dollar'
            f" sold, usual <b>{en(first['bench_mean3_btc'], 2)}</b></div>"
            f'<div class="tr-foot">{len(upcoming)} auctions announced: {counts[ad.WEAK]}'
            f" weaker, {counts[ad.NORMAL]} normal, {counts[ad.STRONG]} stronger.</div></div>",
            unsafe_allow_html=True,
        )
        ui.arena_link(first["cusip"], first["auction_date"], "See it in the Arena")
    # La preuve, en deux lignes : les derniers résultats en direct et la fiabilité en test.
    form = cards.form(ad.live_results(ui.parquet("live_tracking.parquet"), "btc"))
    lines = []
    for family, label in ad.FAMILY_LABELS.items():
        row = record.set_index("family").loc[family] if family in set(record["family"]) else None
        if row is None or not row["weak_count"]:
            continue
        lines.append(
            f"{escape(label)}: <b>{en(row['weak_then_below'] * 100, 0)}%</b>"
            f" (by chance: {en(row['base_rate_below'] * 100, 0)}%)"
        )
    tests = f"{ui.demand_tag(ad.WEAK)} calls that came true in tests. {'. '.join(lines)}."
    if form or lines:
        st.markdown(
            ui.panel(
                "Is it any good?",
                form,
                tests if lines else "",
                [
                    "One square per live result, oldest first. <b>Full green</b>: the forecast"
                    " landed closer than the usual level. <b>Red outline</b>: the usual level"
                    " was closer. <b>Grey</b>: a tie.",
                ],
            ),
            unsafe_allow_html=True,
        )
        ui.link("vues/fiabilite.py", "How we know: Does it work?")
VIEWS = {"list": "List", "range": "Range", "gap": "Difference", "levels": "Forecast vs usual"}
STYLES = {"bars": "Bars", "dots": "Dots", "line": "Line"}
AXES = {"auction": "By auction", "date": "By date"}
HORIZONS = {"7": "Next 7 days", "14": "Next 14 days", "all": "All announced"}


def drivers_of(row: pd.Series) -> pd.Series | None:
    """Les effets de cette enchère, s'ils ont été calculés pour la prévision affichée."""
    if not (ui.OUTPUT_DIR / drivers.DRIVERS_FILE).exists():
        return None
    table = ui.parquet(drivers.DRIVERS_FILE)
    found = table[
        (table["cusip"].astype(str) == str(row["cusip"]))
        & (table["auction_date"] == row["auction_date"])
    ]
    if found.empty or abs(found.iloc[0]["forecast"] - row["pred_btc"]) > 0.005:
        return None
    return found.iloc[0]


def range_chart(table: pd.DataFrame) -> go.Figure:
    """Une ligne par enchère : fourchette probable, niveau habituel (trait) et prévision."""
    figure = go.Figure()
    rows = list(range(len(table)))
    ranged = {"low_btc", "high_btc"} <= set(table.columns)
    if ranged:
        xs, ys = [], []
        for y, low, high in zip(rows, table["low_btc"], table["high_btc"], strict=True):
            xs += [low, high, None]
            ys += [y, y, None]
        figure.add_scatter(
            x=xs, y=ys, mode="lines", name="Likely range (8 in 10)", hoverinfo="skip",
            line={"color": ui.RULE, "width": 12},
        )  # fmt: skip
    info = [
        [title, en(pred, 2), en(usual, 2), ad.range_text(low, high)]
        for title, pred, usual, low, high in zip(
            table["title"], table["pred_btc"], table["bench_mean3_btc"],
            table["low_btc"] if ranged else [float("nan")] * len(table),
            table["high_btc"] if ranged else [float("nan")] * len(table), strict=True,
        )
    ]  # fmt: skip
    hover = (
        "%{customdata[0]}<br>forecast %{customdata[1]}, usual %{customdata[2]}"
        "<br>likely range %{customdata[3]}<extra></extra>"
    )
    figure.add_scatter(
        x=table["bench_mean3_btc"], y=rows, mode="markers", name="Usual",
        marker={"symbol": "line-ns", "size": 16, "line": {"color": ui.INK, "width": 2}},
        customdata=info, hovertemplate=hover,
    )  # fmt: skip
    figure.add_scatter(
        x=table["pred_btc"], y=rows, mode="markers", name="Forecast",
        marker={"symbol": "diamond", "size": 13, "line": {"color": ui.CARD, "width": 1},
                "color": [FORECAST_COLOURS.get(s, ui.MUTED) for s in table["signal"]]},
        customdata=info, hovertemplate=hover,
    )  # fmt: skip
    labels = [
        f"{day:%b} {day.day}  <b>{escape(title.removesuffix(' (reopening)'))}</b>"
        for day, title in zip(table["auction_date"], table["title"], strict=True)
    ]
    figure.update_yaxes(
        tickvals=rows, ticktext=labels, range=[len(table) - 0.4, -0.6], zeroline=False
    )
    figure.update_xaxes(title="Bids per dollar sold")
    figure.update_layout(showlegend=True)
    return figure


def expected_chart(table: pd.DataFrame, view: str, style: str, axis: str) -> go.Figure:
    """Demande attendue des enchères annoncées, selon la vue, la forme et l'axe choisis.

    view : « gap » (prévision − moyenne des 3 dernières) ou « levels » (les deux valeurs).
    style : barres, points ou ligne. axis : une place par enchère, ou la vraie date (les
    enchères d'un même jour sont décalées de quelques heures pour ne pas se cacher).
    """
    if axis == "date":
        # Centrées sur midi : les enchères d'un même jour se placent côte à côte, à 5 h d'écart.
        rank = table.groupby("auction_date").cumcount()
        size = table.groupby("auction_date")["auction_date"].transform("size")
        hours = 12 + (rank - (size - 1) / 2) * 5
        x = list(table["auction_date"] + pd.to_timedelta(hours, unit="h"))
    else:
        x = list(range(len(table)))
    colours = [FORECAST_COLOURS.get(s, ui.MUTED) for s in table["signal"]]
    info = [
        [ui.date_en(d, year=False), t, en(p, 2), en(m, 2), en(g, 3, sign=True)]
        for d, t, p, m, g in zip(
            table["auction_date"], table["title"], table["pred_btc"],
            table["bench_mean3_btc"], table["gap_btc"], strict=True,
        )
    ]  # fmt: skip
    hover = (
        "%{customdata[0]}, %{customdata[1]}<br>forecast %{customdata[2]} vs usual"
        " %{customdata[3]}<br>difference %{customdata[4]}<extra></extra>"
    )
    figure = go.Figure()

    def add(values: pd.Series, name: str, colour: object, symbol: str = "circle") -> None:
        common = {"x": x, "y": values, "name": name, "customdata": info, "hovertemplate": hover}
        if style == "bars":
            figure.add_bar(marker_color=colour, **common)
        elif style == "dots":
            figure.add_scatter(mode="markers", marker={"color": colour, "size": 12,
                               "symbol": symbol, "line": {"color": ui.CARD, "width": 1}},
                               **common)  # fmt: skip
        else:
            figure.add_scatter(mode="lines+markers", line={"color": ui.SERIES[0], "width": 2},
                               marker={"color": colour, "size": 9, "symbol": symbol},
                               **common)  # fmt: skip

    if view == "levels":
        if style == "dots":  # un trait fin relie chaque prévision à sa moyenne des 3 dernières
            pairs_x, pairs_y = [], []
            for position, low, high in zip(
                x, table["bench_mean3_btc"], table["pred_btc"], strict=True
            ):
                pairs_x += [position, position, None]
                pairs_y += [low, high, None]
            figure.add_scatter(x=pairs_x, y=pairs_y, mode="lines", showlegend=False,
                               hoverinfo="skip", line={"color": ui.RULE, "width": 2})  # fmt: skip
        add(table["bench_mean3_btc"], "Usual (last-3 average)", ui.MUTED)
        add(table["pred_btc"], "Forecast", colours, "diamond")
        figure.update_yaxes(title="Bid-to-cover")
        figure.update_layout(showlegend=True, barmode="group")
    else:
        add(table["gap_btc"], "Difference", colours)
        for level in (-SIGNAL_THRESHOLD, SIGNAL_THRESHOLD):
            figure.add_hline(y=level, line={"color": ui.MUTED, "dash": "dot", "width": 1})
        figure.update_yaxes(title="Forecast − usual", zeroline=True)
        figure.update_layout(showlegend=False)
    if axis == "date":
        noon = table["auction_date"].min() + pd.Timedelta(hours=12)
        figure.update_xaxes(tickformat="%b %d", dtick=86_400_000, tick0=noon)  # un trait par jour
        if style == "bars":
            figure.update_traces(width=4 * 3_600_000)  # 4 heures : barres fines, côte à côte
    else:
        labels = [
            f"{day:%b} {day.day}<br>{escape(title)}"
            for day, title in zip(table["auction_date"], table["title"], strict=True)
        ]
        figure.update_xaxes(tickvals=x, ticktext=labels, tickfont={"size": 10})
    figure.update_layout(bargap=0.35)
    return figure


with (
    chart,
    ui.box(
        "gaps",
        "Coming up",
        [
            "<b>7 in 10, fewer bids</b>: the chance that demand lands below its usual level, the"
            " average of the last 3 auctions of the same maturity.",
            "<b>Small curve</b>: the last 8 auctions; dashed line: usual level; dot: forecast."
            " Tap a row to see what drives it. Other charts: <b>Change view</b>.",
            "In the charts, <b>diamond</b>: the forecast. <b>Line</b>: the usual level."
            " <b>Bar</b>: the likely range.",
            f"<b>Red</b>: weaker, at least {THRESHOLD} below usual. <b>Green</b>: stronger, at"
            f" least {THRESHOLD} above. <b>Grey</b>: normal.",
        ],
    ),
):
    if upcoming.empty:
        ui.small("The chart appears once auctions are announced.")
    else:
        # Un seul bouton au-dessus du graphique : les réglages s'ouvrent dans un menu.
        with st.popover("Change view", icon=":material/tune:"):
            view = st.segmented_control(
                "View", list(VIEWS), default="list", format_func=VIEWS.get, required=True,
                key="hero_view",
            ) or "list"  # fmt: skip
            style, axis = "bars", "auction"
            if view not in ("list", "range"):  # ces deux vues n'ont qu'une forme
                style = st.segmented_control(
                    "Shape", list(STYLES), default="bars", format_func=STYLES.get, required=True,
                    key="hero_style",
                ) or "bars"  # fmt: skip
                axis = st.segmented_control(
                    "Axis", list(AXES), default="auction", format_func=AXES.get, required=True,
                    key="hero_axis",
                ) or "auction"  # fmt: skip
            horizon = st.segmented_control(
                "Period", list(HORIZONS), default="all", format_func=HORIZONS.get,
                required=True, key="hero_horizon",
            ) or "all"  # fmt: skip
            families = st.pills(
                "Securities", list(ad.FAMILY_LABELS), selection_mode="multi",
                default=list(ad.FAMILY_LABELS), format_func=ad.FAMILY_LABELS.get,
                key="hero_families",
            ) or list(ad.FAMILY_LABELS)  # fmt: skip
        shown = upcoming[upcoming["family"].isin(families)]
        if horizon != "all":
            limit = ui.today_new_york() + pd.Timedelta(days=int(horizon))
            shown = shown[shown["auction_date"] < limit]
        if view == "levels" and style == "bars":
            # Des barres partent de 0 : l'écart entre 2,79 et 2,87 y serait invisible, et couper
            # l'axe rendrait leur longueur trompeuse. Cette vue s'affiche donc en points.
            style = "dots"
            ui.small("Bars would start at 0 and hide the small differences: shown as dots.")
        if shown.empty:
            ui.small("No announced auction for this choice.")
        elif view == "list":
            history = ad.btc_history(
                ui.parquet("features.parquet", folder="clean"), list(shown["maturity_bucket"])
            )
            effects = {str(row["cusip"]): drivers_of(row) for _, row in shown.iterrows()}
            st.markdown(
                cards.rows(shown, history, effects, ui.today_new_york()), unsafe_allow_html=True
            )
        elif view == "range":
            ui.chart(range_chart(shown.reset_index(drop=True)), height=130 + 27 * len(shown))
        else:
            ui.chart(expected_chart(shown.reset_index(drop=True), view, style, axis), height=380)


def focus_chart(row: pd.Series, period: str) -> go.Figure:
    """Bid-to-cover passé de la maturité, moyenne des 3 dernières et prévision (losange)."""
    features = ui.parquet("features.parquet", folder="clean")
    past = ad.btc_history(features, [row["maturity_bucket"]])
    past = past[past["auction_date"] < row["auction_date"]]
    last3 = past.tail(3)
    months = PERIODS[period]
    if months:
        past = past[past["auction_date"] >= row["auction_date"] - pd.DateOffset(months=months)]
    label = ad.MATURITY_LABELS.get(row["maturity_bucket"], row["maturity_bucket"])
    hover = "%{x|%b %d, %Y}<br>Bid-to-cover %{y:.2f}"
    figure = go.Figure()
    figure.add_scatter(
        x=past["auction_date"], y=past["btc"], mode="lines", name=f"Past {label} auctions",
        line={"color": ui.SERIES[0], "width": 2}, hovertemplate=hover + "<extra></extra>",
    )  # fmt: skip
    figure.add_scatter(
        x=last3["auction_date"], y=last3["btc"], mode="markers", showlegend=False,
        marker={"color": ui.SERIES[0], "size": 9, "line": {"color": ui.CARD, "width": 2}},
        hovertemplate=hover + "<extra>one of the last 3</extra>",
    )  # fmt: skip
    mean3, pred = row["bench_mean3_btc"], row["pred_btc"]
    if not last3.empty and pd.notna(mean3):
        figure.add_scatter(
            x=[last3["auction_date"].min(), row["auction_date"]], y=[mean3, mean3],
            mode="lines", name=f"Last-3 average {en(mean3, 2)}",
            line={"color": ui.NAVY, "dash": "dash", "width": 2},
            hovertemplate=f"Last-3 average {en(mean3, 2)}<extra></extra>",
        )  # fmt: skip
    if pd.notna(pred):
        low, high = row.get("low_btc"), row.get("high_btc")
        ranged = low is not None and pd.notna(low) and pd.notna(high)
        whisker = (
            {"type": "data", "symmetric": False, "array": [high - pred],
             "arrayminus": [pred - low], "color": ui.MUTED, "thickness": 1.5, "width": 8}
            if ranged else None
        )  # fmt: skip
        span = f"<br>Likely range {ad.range_text(low, high)}" if ranged else ""
        figure.add_scatter(
            x=[row["auction_date"]], y=[pred], mode="markers", name=f"Forecast {en(pred, 2)}",
            error_y=whisker,
            marker={"symbol": "diamond", "size": 14, "line": {"color": ui.CARD, "width": 2},
                    "color": FORECAST_COLOURS.get(row["signal"], ui.MUTED)},
            hovertemplate=f"{ui.date_en(row['auction_date'])}<br>Forecast {en(pred, 2)}"
            f"{span}<extra></extra>",
        )  # fmt: skip
    first = past["auction_date"].min() if not past.empty else row["auction_date"]
    room = pd.Timedelta(days=max(3, (row["auction_date"] - first).days // 25))  # marge à droite
    figure.update_xaxes(range=[first - room, row["auction_date"] + room])
    return figure


def why_chart(row: pd.Series) -> go.Figure:
    """Du niveau habituel à la prévision, effet par effet (module drivers)."""
    figure = go.Figure()
    names = ["Usual", *ad.DRIVER_LABELS.values(), "Forecast"]
    level = row["usual"]
    bases, heights, path = [], [], [level]
    for key in ad.DRIVER_LABELS:
        bases.append(level)
        heights.append(row[key])
        level += row[key]
        path.append(level)
    for i, value in enumerate(path):  # les paliers qui relient deux étapes
        figure.add_scatter(x=[names[i], names[i + 1]], y=[value, value], mode="lines",
                           line={"color": ui.MUTED, "width": 1, "dash": "dot"},
                           hoverinfo="skip")  # fmt: skip
    figure.add_bar(
        x=names[1:-1], y=heights, base=bases, width=0.5,
        marker_color=[ui.UP if h > 0 else ui.ALERT for h in heights],
        hovertemplate="%{x}: %{customdata}<extra></extra>",
        customdata=[en(h, 3, sign=True) for h in heights],
    )  # fmt: skip
    figure.add_scatter(
        x=[names[0], names[-1]], y=[path[0], path[-1]], mode="markers", hoverinfo="skip",
        marker={"symbol": ["line-ew", "diamond"], "size": [30, 15],
                "color": [ui.INK, ui.SERIES[0]], "line": {"color": ui.INK, "width": [3, 0]}},
    )  # fmt: skip
    tops = [path[0], *[max(b, b + h) for b, h in zip(bases, heights, strict=True)], path[-1]]
    texts = [en(path[0], 2), *[en(h, 2, sign=True) for h in heights], en(path[-1], 2)]
    for name, top, text in zip(names, tops, texts, strict=True):
        figure.add_annotation(x=name, y=top, text=f"<b>{text}</b>", showarrow=False, yshift=18,
                              font={"color": ui.INK, "size": 14})  # fmt: skip
    room = max(max(tops) - min(path), 0.04)
    figure.update_yaxes(range=[min(path) - room * 0.25, max(tops) + room * 0.45], visible=False)
    figure.update_xaxes(
        categoryorder="array", categoryarray=names, tickangle=0, tickvals=names,
        ticktext=[name.replace(" ", "<br>", 1) for name in names],
    )  # fmt: skip
    figure.update_layout(showlegend=False)
    return figure


# --- Une enchère en détail : sa prévision face à son propre passé ---------------------------
with st.container(border=True, key="panel_focus"):
    st.markdown(ui.panel_head("Auction in detail", GUIDES["focus"]), unsafe_allow_html=True)
    if upcoming.empty:
        st.markdown(
            '<div class="tr-small">The detail appears here once an auction is announced.</div>',
            unsafe_allow_html=True,
        )
    else:
        names = [
            " · ".join([ui.date_en(r.auction_date, year=False), r.title,
                        ad.amount(r.offering_amt, bool(r.offering_estimated))])
            for r in upcoming.itertuples()
        ]  # fmt: skip
        choice = st.selectbox(
            "Auction", range(len(upcoming)), format_func=names.__getitem__,
            label_visibility="collapsed",
        )  # fmt: skip
        row = upcoming.iloc[choice]
        chance = row["chance_below"]
        words = "" if pd.isna(chance) else f" {escape(ad.chance_words(chance)[1])}."
        st.markdown(
            f'<div class="tr-reading">{ui.demand_tag(row["signal"])}'
            f" Forecast <b>{en(row['pred_btc'], 2)}</b>, usual"
            f" <b>{en(row['bench_mean3_btc'], 2)}</b>.{words}</div>",
            unsafe_allow_html=True,
        )
        effects = drivers_of(row)
        if effects is None:
            past_side = st.container()
        else:
            why_side, past_side = st.columns(2, gap="medium")
            with why_side:
                st.markdown('<div class="tr-sub">Why this forecast?</div>', unsafe_allow_html=True)
                ui.chart(why_chart(effects), height=340)
        with past_side:
            st.markdown('<div class="tr-sub">Past auctions</div>', unsafe_allow_html=True)
            default = DEFAULT_PERIOD.get(row["family"], "1Y")
            period = st.segmented_control(
                "Period", list(PERIODS), default=default, required=True,
                label_visibility="collapsed", key=f"focus_period_{row['family']}",
            ) or default  # fmt: skip
            ui.chart(focus_chart(row, period), height=300)

# --- Toutes les enchères annoncées, une seule fois -----------------------------------------
if upcoming.empty:
    body = '<div class="tr-panel-note">No bill, note or bond auction has been announced yet.</div>'
    note = ""
else:
    body = ui.upcoming_html(upcoming, more=True)
    note = ""
with st.expander("All the numbers"):
    st.markdown(
        ui.panel("Upcoming auctions", body, note, GUIDES["upcoming"]), unsafe_allow_html=True
    )
provisional = st.session_state.get("provisional")
if provisional is not None and not provisional.empty:
    computed = pd.Timestamp(provisional["computed_at"].iloc[0])
    with st.expander(f"Provisional forecast of {ui.moment_en(computed)} (not recorded)"):
        fresh = ad.upcoming_table(
            provisional.assign(predicted_at=provisional["computed_at"]), auctions,
            ui.today_new_york(), widths=ui.range_widths(),
        )  # fmt: skip
        if fresh.empty:
            st.write("No upcoming auction in this refresh.")
        else:
            st.markdown(ui.upcoming_html(fresh, more=True), unsafe_allow_html=True)


ui.next_step(
    "vues/fiabilite.py",
    "Does it work?",
    "Is it any good? See the score.",
)
