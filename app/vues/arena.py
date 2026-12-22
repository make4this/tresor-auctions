"""Page « Auction Arena » : la salle des ventes.

Une adjudication passée y est rejouée (replay clairement signalé : les totaux sont réels,
l'ordre et la taille de chaque offre levée sont illustratifs), ou une adjudication à venir y
est présentée avec la prévision du modèle. Sous la salle, l'analyse : le modèle face au marché
pour cette maturité, et ce sur quoi le modèle s'appuie.
"""

from __future__ import annotations

import json
import secrets
import zlib
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor import arena, journal_theme, pixels
from tresor.formats import en

TEMPLATE = Path(__file__).resolve().parents[1] / "arena" / "arena.html"
RECENT = 60  # adjudications passées proposées dans la liste (les plus récentes)
MODES = {
    "replay": ui.words("Replay a past auction", "Past auctions"),
    "upcoming": ui.words("Upcoming lots", "Upcoming"),
}

ui.page_header(
    "Auction Arena",
    "Replay a real Treasury auction. Totals are real; the paddle bids are illustrative.",
)

lots = ui.arena_lots()
upcoming = ad.upcoming_table(
    ui.parquet("predictions_log.parquet"),
    ui.parquet("auctions.parquet", folder="clean"),
    ui.today_new_york(),
    widths=ui.range_widths(),
)
upcoming = ad.add_chances(upcoming, ui.parquet("backtest_predictions.parquet"), ui.today_new_york())


def label(row: pd.Series) -> str:
    origin = "live record" if row["source"] == arena.LIVE else "backtest"
    return f"{ui.date_en(row['auction_date'])} · {arena.lot_title(row)} · {origin}"


# Arrivée par un lien (page d'accueil, jeu) : ?lot=CUSIP&date=AAAA-MM-JJ ouvre cette adjudication,
# puis quitte l'adresse, pour que le visiteur puisse ensuite en choisir une autre.
wanted = (st.query_params.get("lot"), st.query_params.get("date"))
if wanted[0]:
    for name in ("lot", "date"):
        if name in st.query_params:
            del st.query_params[name]
    day = pd.to_datetime(wanted[1], errors="coerce") if wanted[1] else None

    def find(frame: pd.DataFrame) -> int | None:
        hits = frame["cusip"].astype(str) == wanted[0]
        if day is not None and pd.notna(day):
            hits &= pd.to_datetime(frame["auction_date"]) == day
        return int(hits.to_numpy().nonzero()[0][0]) if hits.any() else None

    if not upcoming.empty and (index := find(upcoming)) is not None:
        st.session_state["arena_mode"], st.session_state["arena_upcoming"] = "upcoming", index
    elif not lots.empty and (index := find(lots)) is not None:
        st.session_state["arena_mode"], st.session_state["arena_random"] = "replay", index

pick, extra = st.columns([3, 1], vertical_alignment="bottom")
mode = (
    pick.segmented_control(
        "Show",
        list(MODES),
        default="replay",
        format_func=MODES.get,
        required=True,
        key="arena_mode",
        label_visibility="collapsed",
    )  # fmt: skip
    or "replay"
)

if mode == "upcoming":
    if upcoming.empty:
        st.markdown(
            ui.panel("Upcoming lots", '<div class="tr-panel-note">No auction announced.</div>'),
            unsafe_allow_html=True,
        )
        st.stop()
    names = [
        f"{ui.date_en(r.auction_date, year=False)} · {r.title} ·"
        f" {ad.amount(r.offering_amt, bool(r.offering_estimated))}"
        for r in upcoming.itertuples()
    ]
    index = st.selectbox(
        "Lot", range(len(upcoming)), format_func=names.__getitem__, key="arena_upcoming",
        label_visibility="collapsed",
    )  # fmt: skip
    row = upcoming.iloc[index]
    payload = arena.preview_payload(row)
    family, bucket = row["family"], row["maturity_bucket"]
    current = None
else:
    if lots.empty:
        ui.small("The replays appear once the models have been tested.")
        st.stop()
    if extra.button(ui.words("Surprise me", "Random auction"),
                    icon=ui.words(":material/casino:", ":material/shuffle:"), width="stretch",
                    help="A random auction from 2014-2026."):  # fmt: skip
        st.session_state["arena_random"] = int(secrets.randbelow(len(lots)))
    choices = list(range(min(RECENT, len(lots))))
    chosen = st.session_state.get("arena_random")
    if chosen is not None and chosen not in choices:
        choices = [chosen, *choices]
    index = st.selectbox(
        "Auction", choices, format_func=lambda i: label(lots.iloc[i]),
        index=choices.index(chosen) if chosen in choices else 0, key=f"arena_lot_{chosen}",
        label_visibility="collapsed",
    )  # fmt: skip
    row = lots.iloc[index]
    seed = zlib.crc32(f"{row['cusip']}{row['auction_date']:%Y%m%d}".encode())  # même lot, même jeu
    payload = arena.lot_payload(row, seed)
    family, bucket = row["family"], row["maturity_bucket"]
    current = row

html = (
    TEMPLATE.read_text(encoding="utf-8")
    .replace("__ARENA_DATA__", json.dumps(payload))
    .replace("__PIXELS__", json.dumps(pixels.bundle()))
    .replace("__MODE__", json.dumps(ui.site_mode()))
)
if ui.site_mode() == ui.FINANCE:
    html = journal_theme.arena(html)  # le papier clair du journal
    if ui.site_theme() == ui.NIGHT:
        html = journal_theme.night(html)  # de nuit
with st.container(key="arena"):
    st.iframe(html, height=860)  # remplace components.html, annoncé comme supprimé

# --- Analyse : le modèle face au marché, pour cette maturité ------------------------------------
history = lots[(lots["family"] == family) & (lots["maturity_bucket"] == bucket)].sort_values(
    "auction_date"
)
YEARS = 1 if family == "bill" else 3  # les bills ont lieu chaque semaine : un an suffit
history = history[
    history["auction_date"] >= history["auction_date"].max() - pd.DateOffset(years=YEARS)
]
left, right = st.columns([1.6, 1], gap="medium")
with (
    left,
    ui.box(
        "arena_history",
        f"Model vs market: {arena.lot_title(row).split(' (')[0]} auctions, last"
        f" {'year' if YEARS == 1 else f'{YEARS} years'}",
        [
            "<b>Line</b>: the real bid-to-cover of each auction. <b>Diamonds</b>: the model's"
            " forecast, made before each auction. <b>Shaded band</b>: its 80% likely range.",
            "Forecasts come from the live record when there is one, otherwise from the backtest"
            " (model trained on earlier quarters only).",
            "The ringed point is the auction in the room.",
        ],
    ),
):
    if history.empty:
        ui.small("No past auction of this maturity with a forecast.")
    else:
        figure = go.Figure()
        band = history.dropna(subset=["low", "high"])
        figure.add_scatter(
            x=list(band["auction_date"]) + list(band["auction_date"][::-1]),
            y=list(band["high"]) + list(band["low"][::-1]), fill="toself",
            fillcolor="rgba(201,164,92,0.2)", line={"width": 0}, name="Model's 80% range",
            hoverinfo="skip",
        )  # fmt: skip
        figure.add_scatter(
            x=history["auction_date"], y=history["btc"], mode="lines+markers", name="Actual",
            line={"color": ui.SERIES[0], "width": 2}, marker={"size": 6},
            hovertemplate="%{x|%b %d, %Y}<br>actual %{y:.2f}<extra></extra>",
        )  # fmt: skip
        figure.add_scatter(
            x=history["auction_date"], y=history["prediction_btc"], mode="markers",
            name="Model forecast",
            marker={"symbol": "diamond", "size": 8, "color": ui.PRIMARY,
                    "line": {"color": ui.CARD, "width": 1}},
            hovertemplate="%{x|%b %d, %Y}<br>forecast %{y:.2f}<extra></extra>",
        )  # fmt: skip
        if current is not None:
            figure.add_scatter(
                x=[current["auction_date"]], y=[current["btc"]], mode="markers",
                name="In the room",
                marker={"size": 18, "color": "rgba(0,0,0,0)",
                        "line": {"color": ui.INK, "width": 2}},
                hovertemplate="in the room: %{y:.2f}<extra></extra>",
            )  # fmt: skip
        figure.update_yaxes(title="Bid-to-cover", tickformat=".2f")
        figure.update_xaxes(nticks=5, tickangle=0)
        figure.update_layout(showlegend=True)
        ui.chart(figure, height=330)
        done = history.dropna(subset=["low", "high"])
        if not done.empty:
            inside = ((done["btc"] >= done["low"]) & (done["btc"] <= done["high"])).mean()
            miss = (done["btc"] - done["prediction_btc"]).abs().mean()
            rule = (done["btc"] - done["mean3"]).abs().mean()
            ui.small(
                f"Over these {len(done)} auctions: average miss {en(miss, 2)} for the model,"
                f" {en(rule, 2)} for the usual level; {en(inside * 100, 0)}% inside the range."
            )

importance = ui.csv("feature_importance.csv")
part = importance[(importance["family"] == family) & (importance["target"] == "btc")]
with (
    right,
    ui.box(
        "arena_drivers",
        "What the model leans on",
        [
            "Share of the forecast explained by each variable (SHAP), for this family of"
            " securities, on 2022-2026 auctions.",
            "It describes the model in general, not this auction alone.",
        ],
    ),
):
    if part.empty:
        ui.small("No explanation computed yet.")
    else:
        top = part.sort_values("shap_share", ascending=False).head(7)[::-1]
        figure = go.Figure(
            go.Bar(
                x=top["shap_share"] * 100,
                y=[ad.feature_label(f) for f in top["feature"]],
                orientation="h",
                marker_color=ui.PRIMARY,
                hovertemplate="%{y}: %{x:.0f}%<extra></extra>",
            )
        )
        figure.update_xaxes(ticksuffix="%")
        figure.update_yaxes(automargin=True)  # noms des variables jamais coupés
        figure.update_layout(showlegend=False, margin={"l": 10, "r": 10, "t": 10, "b": 10})
        ui.chart(figure, height=330)
        ui.small(
            f"Model shown: {escape(ad.MODEL_LABELS.get(part['model'].iloc[0], ''))}, the best"
            " single model picked on 2014-2019."
        )

ui.next_step(
    "vues/jeu.py",
    "Beat the model",
    "Think you read auctions better than the model? Call ten of them, higher or lower.",
)
