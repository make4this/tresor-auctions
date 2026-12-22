"""Page d'accueil : tableau de bord en panneaux (enchères à venir, lecture d'une enchère,
demande attendue, taux du jour, fiabilité des modèles, sources, résultats clés).

Chaque panneau a une courte aide « How to read », ouverte au clic sur son titre. Tous les
chiffres sont lus dans les fichiers de data/, comme sur les autres pages.
"""

from __future__ import annotations

import re
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor import cards, drivers, exports, pixels
from tresor import intervals as iv
from tresor.formats import en

PERIODS = {"6M": 6, "1Y": 12, "3Y": 36, "All": None}  # en mois
# Vue par défaut : 6 mois pour les bills (une enchère par semaine), 3 ans pour les coupons.
DEFAULT_PERIOD = {"bill": "6M", "nominal_coupon": "3Y"}
SIDE_COLOURS = {"weak": ui.ALERT, "strong": ui.UP}  # le côté le plus probable


def side_colour(below: float) -> str:
    """Rouge si moins d'offres est plus probable, vert si plus, gris si c'est trop serré."""
    return SIDE_COLOURS.get(cards.chance(below)[0], ui.MUTED)


GUIDES = {
    "upcoming": ui.upcoming_guide(chances=True),
    "focus": [
        "<b>Bars</b>: what moves the forecast away from the usual level. <b>Recent"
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
live = ad.live_results(ui.parquet("live_tracking.parquet"), "btc")

# --- En une phrase : ce que fait le site -----------------------------------------------------
st.markdown(
    '<div class="tr-lead"><h1>Will the next US Treasury auctions draw more or fewer bids than'
    " usual?</h1><p>More bids mean stronger demand for US debt. Usual is the average of the last"
    " 3 auctions of the same maturity.</p></div>",
    unsafe_allow_html=True,
)

# --- L'essentiel en 2 secondes : la prochaine enchère et la demande attendue ------------------
with st.container(key="home_grid"):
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
        family = ad.FAMILY_LABELS[first["family"]].lower()
        size = ad.amount(first["offering_amt"], bool(first["offering_estimated"]))
        st.markdown(
            f'<div class="tr-hero tr-with-sprite">{pixels.auctioneer(4)}'
            f'<div class="tr-kicker">Next auction · {soon}</div>'
            f'<div class="tr-when">{escape(ui.date_en(first["auction_date"], year=False))}</div>'
            f'<div class="tr-what">{escape(first["title"])} · {escape(family)} · {escape(size)}'
            f"</div>{ui.chance_row(first['chance_below'])}"
            f'<div class="tr-line">Bid-to-cover forecast <b>{en(first["pred_btc"], 2)}</b>,'
            f" usual <b>{en(first['bench_mean3_btc'], 2)}</b>: the dollars bid for each dollar"
            " sold.</div>"
            f'<div class="tr-foot">{cards.outlook(upcoming["chance_below"])}</div></div>',
            unsafe_allow_html=True,
        )
        ui.arena_link(
            first["cusip"], first["auction_date"], "See it in the Arena", "See this auction"
        )
    # La preuve : les derniers résultats en direct, puis le score depuis le début.
    if not live.empty:
        st.markdown(
            ui.panel(
                "Is it any good?",
                cards.form(live),
                cards.live_score(live),
                [
                    "One square per live result, oldest first. <b>Full green</b>: the forecast"
                    " landed closer than the usual level. <b>Red outline</b>: the usual level"
                    " was closer. <b>Grey</b>: a tie.",
                ],
            ),
            unsafe_allow_html=True,
        )
        ui.link("vues/fiabilite.py", "Full score: Does it work?")
VIEWS = {"list": "List", "range": "Range"}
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
                "color": [side_colour(chance) for chance in table["chance_below"]]},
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


def calendar_file(table: pd.DataFrame) -> bytes:
    """Les enchères annoncées, avec leur heure limite quand le Trésor l'a publiée."""
    times = {}
    path = ui.CLEAN_DIR.parent / "raw" / "treasurydirect_upcoming.parquet"
    if path.exists():
        raw = ui.parquet(path.name, folder="raw")
        if {"cusip", "competitiveAuctionCloseTime"} <= set(raw.columns):
            times = dict(
                zip(raw["cusip"].astype(str), raw["competitiveAuctionCloseTime"], strict=True)
            )
    events = [
        {
            "cusip": row["cusip"],
            "day": row["auction_date"],
            "time": times.get(str(row["cusip"])),
            "title": f"US Treasury auction: {row['title']}",
            "text": f"Forecast bid-to-cover {en(row['pred_btc'], 2)}, usual"
            f" {en(row['bench_mean3_btc'], 2)}. {exports.DISCLAIMER}",
        }
        for _, row in table.iterrows()
    ]
    return exports.calendar(events, pd.Timestamp.now(tz="UTC"), ui.SITE_URL)


def brief_file(table: pd.DataFrame, latest: pd.DataFrame) -> bytes:
    """La fiche de la semaine : enchères à venir, cinq derniers résultats, score en direct."""
    coming = []
    for _, row in table.iterrows():
        side, number, words = cards.chance(row["chance_below"])
        coming.append(
            [
                ui.date_en(row["auction_date"], year=False),
                row["title"],
                ad.amount(row["offering_amt"], bool(row["offering_estimated"])),
                en(row["pred_btc"], 2),
                en(row["bench_mean3_btc"], 2),
                ad.range_text(row.get("low_btc"), row.get("high_btc")),
                words if side in ("", "even") else f"{number} {words}",
            ]
        )
    done = [
        [
            ui.date_en(row.auction_date, year=False),
            ad.MATURITY_LABELS.get(row.maturity_bucket, row.maturity_bucket),
            en(row.actual, 2),
            en(row.pred, 2),
            en(row.bench_mean3, 2),
            row.grade or "–",
        ]
        for row in latest.itertuples()
    ]
    score = re.sub(r"<[^>]+>", "", cards.live_score(live)) if not live.empty else ""
    return exports.brief(
        ui.date_en(ui.today_new_york()),
        ui.moment_en(ui.json_file("live_status.json").get("run_at")),
        coming, done, score, ui.SITE_URL,
    )  # fmt: skip


latest = ui.with_grades(live.iloc[::-1].head(5)) if not live.empty else live

with (
    chart,
    ui.box(
        "gaps",
        "Coming up",
        [
            ui.words("<b>7 in 10, fewer bids</b>", "<b>70%, fewer bids</b>")
            + ": the chance that demand lands below its usual level, the"
            " average of the last 3 auctions of the same maturity.",
            "<b>Small curve</b>: the last 8 auctions; dashed line: usual level; dot: forecast."
            " Tap a row to see what drives it. Other charts: <b>Change view</b>.",
            "In the charts, <b>diamond</b>: the forecast. <b>Line</b>: the usual level."
            " <b>Bar</b>: the likely range.",
            "<b>Red</b>: fewer bids more likely. <b>Green</b>: more bids. <b>Grey</b>: a coin"
            " toss.",
        ],
    ),
):
    if upcoming.empty:
        ui.small("The chart appears once auctions are announced.")
    else:
        # Les réglages s'ouvrent dans un menu, à côté de ce que l'on peut emporter.
        with st.container(horizontal=True, key="home_tools", gap="small"):
            settings = st.popover("Change view", icon=":material/tune:")
            st.download_button(
                "Calendar", calendar_file(upcoming), "treasury_auctions.ics", "text/calendar",
                icon=":material/event:", on_click="ignore",
                help="Every announced auction, for Apple, Google or Outlook calendars.",
            )  # fmt: skip
            st.download_button(
                "Weekly brief", brief_file(upcoming, latest),
                f"covercast_brief_{ui.today_new_york():%Y-%m-%d}.html", "text/html",
                icon=":material/description:", on_click="ignore",
                help="One page to read, print or forward.",
            )  # fmt: skip
        with settings:
            view = st.segmented_control(
                "View", list(VIEWS), default="list", format_func=VIEWS.get, required=True,
                key="hero_view",
            ) or "list"  # fmt: skip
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
        if shown.empty:
            ui.small("No announced auction for this choice.")
        elif view == "list":
            history = ad.btc_history(
                ui.parquet("features.parquet", folder="clean"), list(shown["maturity_bucket"])
            )
            effects = {str(row["cusip"]): drivers_of(row) for _, row in shown.iterrows()}
            st.markdown(
                cards.rows(
                    shown,
                    history,
                    effects,
                    ui.today_new_york(),
                    percent=ui.site_mode() == ui.FINANCE,
                ),
                unsafe_allow_html=True,
            )
        else:
            ui.chart(range_chart(shown.reset_index(drop=True)), height=130 + 27 * len(shown))

# --- Les derniers résultats : ce qui s'est passé, et qui avait vu juste -------------------------
if not latest.empty:
    st.markdown(
        ui.panel(
            "Latest results",
            cards.results(
                latest.head(3), iv.errors(backtest), {g: ui.grade_tag(g) for g in "ABCDF"}
            ),
            guide=[
                "<b>Big number</b>: the bid-to-cover published by the Treasury. The forecast was"
                " frozen before the auction.",
                ui.GRADE_GUIDE,
            ],
        ),
        unsafe_allow_html=True,
    )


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
                    "color": side_colour(row["chance_below"])},
            hovertemplate=f"{ui.date_en(row['auction_date'])}<br>Forecast {en(pred, 2)}"
            f"{span}<extra></extra>",
        )  # fmt: skip
    first = past["auction_date"].min() if not past.empty else row["auction_date"]
    room = pd.Timedelta(days=max(3, (row["auction_date"] - first).days // 25))  # marge à droite
    figure.update_xaxes(range=[first - room, row["auction_date"] + room])
    return figure


def why_chart(row: pd.Series) -> go.Figure:
    """Ce qui écarte la prévision du niveau habituel : une barre par effet (module drivers)."""
    names = list(ad.DRIVER_LABELS.values())[::-1]
    effects = [float(row[key]) for key in ad.DRIVER_LABELS][::-1]
    figure = go.Figure(
        go.Bar(
            x=effects, y=names, orientation="h", width=0.5,
            marker_color=[ui.UP if effect > 0 else ui.ALERT for effect in effects],
            text=[en(effect, 2, sign=True) for effect in effects], textposition="outside",
            textfont={"color": ui.INK, "size": 14}, cliponaxis=False,
            hovertemplate="%{y}: %{text}<extra></extra>",
        )
    )  # fmt: skip
    room = max(0.15, 1.35 * max(map(abs, effects)))  # même échelle d'une enchère à l'autre
    figure.update_xaxes(
        range=[-room, room], title="Effect on the bid-to-cover", nticks=5, tickformat="+.2f"
    )
    figure.add_vline(x=0, line={"color": ui.MUTED, "width": 1})
    figure.update_layout(showlegend=False)
    return figure


def why_title(row: pd.Series) -> str:
    """L'effet principal, en une phrase."""
    key = max(ad.DRIVER_LABELS, key=lambda name: abs(row[name]))
    if round(abs(row[key]), 2) == 0:
        return "Nothing pulls it far from usual"
    way = "up" if row[key] > 0 else "down"
    return f"{ad.DRIVER_LABELS[key]} pull it {way} the most"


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
        words = "" if pd.isna(chance) else f" {escape(ui.chance_sentence(chance))}."
        st.markdown(
            f'<div class="tr-reading">Forecast'
            f" <b>{en(row['pred_btc'], 2)}</b>, usual"
            f" <b>{en(row['bench_mean3_btc'], 2)}</b>.{words}</div>",
            unsafe_allow_html=True,
        )
        effects = drivers_of(row)
        if effects is None:
            past_side = st.container()
        else:
            why_side, past_side = st.columns(2, gap="medium")
            with why_side:
                st.markdown(
                    f'<div class="tr-sub">{escape(why_title(effects))}</div>',
                    unsafe_allow_html=True,
                )
                ui.chart(why_chart(effects), height=260)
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
        fresh = ad.add_chances(fresh, backtest, ui.today_new_york())
        if fresh.empty:
            st.write("No upcoming auction in this refresh.")
        else:
            st.markdown(ui.upcoming_html(fresh, more=True), unsafe_allow_html=True)


ui.next_step(
    "vues/methodologie.py",
    "How it works",
    "Where does a forecast come from? One real auction, told in five scenes.",
)
