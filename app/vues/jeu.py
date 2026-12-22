"""Page « Beat the model » : un jeu « plus haut ou plus bas ». Le visiteur voit une vraie
enchère passée de notes ou de bonds, avec l'essentiel de ce qui était connu la veille, et dit si
la demande finira au-dessus ou en dessous de son niveau habituel. La réponse s'affiche tout de
suite, avec ce qu'avait annoncé le modèle à l'époque. Dix enchères par partie.

L'état de la partie (graine, manche, réponses) est gardé dans st.session_state : rien n'est
enregistré côté serveur.
"""

from __future__ import annotations

import secrets
from html import escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor import pixels
from tresor.formats import en

WORDS = {ad.UP: "higher", ad.DOWN: "lower"}
ARROWS = {ad.UP: "▲", ad.DOWN: "▼"}

pool = ad.game_pool(
    ui.parquet("backtest_predictions.parquet"), ui.parquet("features.parquet", folder="clean")
)
auctions = ui.parquet("auctions.parquet", folder="clean")


today = ui.today_new_york()
DAILY_SEED = int(f"{today:%Y%m%d}")  # la même partie du jour pour tout le monde


def new_game(daily: bool = False) -> None:
    seed = DAILY_SEED if daily else secrets.randbelow(2**31)
    name = f"Daily challenge, {ui.date_en(today, year=False)}" if daily else "Practice game"
    st.session_state["game"] = {"seed": seed, "name": name, "step": 0, "results": []}


def share_text(name: str) -> str:
    """Le score en carrés, à coller dans un message, sans dévoiler les réponses."""
    lines = [f"CoverCast · {name}"]
    for who, key, score in (("Me", "you_right", "you"), ("Model", "model_right", "model")):
        squares = "".join("🟩" if r[key] else "🟥" for r in results)
        lines.append(f"{squares} {who} {summary[score]}/{summary['played']}")
    return "\n".join([*lines, ui.SITE_URL])


def verdict_tag(right: bool) -> str:
    return ui.signed(1 if right else -1, "Right" if right else "Wrong")


ui.page_header(
    "Beat the model",
    "Ten real auctions a day, the same for everyone. More or fewer bids than usual?",
)

if pool.empty:
    ui.small("The game appears once the models have been tested.")
    st.stop()
if "game" not in st.session_state:
    new_game(daily=True)
game = st.session_state["game"]
rounds = ad.game_draw(pool, game["seed"])
results = game["results"]
summary = ad.game_summary(results)
step = game["step"]
st.progress(min(len(results) / len(rounds), 1.0), text=game["name"])

st.markdown(
    ui.stats(
        [
            (f"{min(step + 1, len(rounds))} / {len(rounds)}", "auction"),
            (en(summary["you"], 0), "right calls by <b>you</b>"),
            (en(summary["model"], 0), "right calls by <b>the model</b>"),
        ],
        three=True,
    ),
    unsafe_allow_html=True,
)


def history_chart(row: pd.Series, answered: bool) -> go.Figure:
    """Les derniers bid-to-cover de la maturité et le niveau habituel ; après la réponse, le
    résultat de l'enchère."""
    past = ad.game_history(auctions, row)
    figure = go.Figure()
    figure.add_scatter(
        x=past["auction_date"], y=past["btc"], mode="lines+markers", name="Previous auctions",
        line={"color": ui.INK, "width": 2}, marker={"size": 8, "color": ui.INK},
        hovertemplate="%{x|%b %d, %Y}: %{y:.2f}<extra></extra>",
    )  # fmt: skip
    start = past["auction_date"].iloc[-3] if len(past) >= 3 else row["auction_date"]
    figure.add_scatter(
        x=[start, row["auction_date"]], y=[row["mean3"]] * 2, mode="lines",
        name=f"Usual level {en(row['mean3'], 2)}",
        line={"color": ui.PRIMARY, "dash": "dash", "width": 2},
        hovertemplate=f"Usual level {en(row['mean3'], 2)}<extra></extra>",
    )  # fmt: skip
    if answered:
        colour = ui.UP if row["actual"] > row["mean3"] else ui.ALERT
        figure.add_scatter(
            x=[row["auction_date"]], y=[row["actual"]], mode="markers",
            name=f"Result {en(row['actual'], 2)}",
            marker={"size": 16, "color": colour, "symbol": "star",
                    "line": {"color": ui.CARD, "width": 2}},
            hovertemplate=f"Result {en(row['actual'], 2)}<extra></extra>",
        )  # fmt: skip
    figure.update_yaxes(title="Bid-to-cover", tickformat=".2f")
    # Mois et année sur deux lignes : sur téléphone, « Mar 2014 » côte à côte se chevauchaient.
    figure.update_xaxes(nticks=5, tickangle=0, tickformat="%b<br>%Y")
    figure.update_layout(showlegend=True)
    return figure


# --- Fin de partie ------------------------------------------------------------------------------
if step >= len(rounds):
    hit_rate = float(
        np.mean((pool["actual"] > pool["mean3"]) == (pool["prediction"] > pool["mean3"]))
    )
    rows = [
        [
            escape(ad.auction_title(row["maturity_bucket"], row["family"], row["is_reopening"])),
            escape(ui.date_en(row["auction_date"])),
            en(row["mean3"], 2),
            f"<b>{en(row['actual'], 2)}</b> {ARROWS[result['truth']]}",
            f"{ARROWS[result['choice']]} {verdict_tag(result['you_right'])}",
            f"{ARROWS[result['model']]} {verdict_tag(result['model_right'])}",
        ]
        for (_, row), result in zip(rounds.iterrows(), results, strict=True)
    ]
    st.markdown(
        f'<div class="tr-hero tr-with-sprite">{pixels.auctioneer(4)}'
        f'<div class="tr-kicker">{escape(game["name"])}</div>'
        f'<div class="tr-when">{escape(summary["verdict"])}</div>'
        f'<div class="tr-score">{summary["you"]} / {summary["played"]}</div>'
        f'<div class="tr-line">your right calls. The model: <b>{summary["model"]} /'
        f" {summary['played']}</b>. Over all 2014-2026 notes and bonds it gets"
        f" <b>{en(hit_rate * 100, 0)}%</b> right, a coin flip 50%.</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown('<div class="tr-sub">Share your score</div>', unsafe_allow_html=True)
    st.code(share_text(game["name"]), language=None, wrap_lines=True)
    if st.button("Play a practice game", icon=":material/replay:", type="primary"):
        new_game()
        st.rerun()
    st.markdown(
        ui.panel(
            "Your ten calls",
            ui.table(["Auction", "Date", "Usual", "Result", "You", "Model"], rows, right={2, 3}),
            "Over ten auctions, luck matters as much as skill.",
        ),
        unsafe_allow_html=True,
    )
    ui.next_step(
        "vues/fiabilite.py",
        "Does it work?",
        "How the model does over 12 years of auctions, not just ten.",
    )
    st.stop()

# --- La manche en cours : la carte, la question, puis la réponse -------------------------------
row = rounds.iloc[step]
answered = len(results) > step
title = ad.auction_title(row["maturity_bucket"], row["family"], row["is_reopening"])
change = row["offering_change"]
size_note = (
    "first of its kind"
    if pd.isna(change)
    else f"{en(np.expm1(change) * 100, 0, sign=True)}% vs the last one"
)
yield_move = row["rate_chg_since_announce"]
st.markdown(
    f'<div class="tr-hero tr-with-sprite">{pixels.bidder(step, 4, number=str(10 + step * 7))}'
    f'<div class="tr-kicker">Auction {step + 1} of {len(rounds)}</div>'
    f'<div class="tr-when">{escape(title)}</div>'
    f'<div class="tr-what">{escape(ui.date_en(row["auction_date"]))}</div>'
    + ui.stats(
        [
            (en(row["mean3"], 2), "<b>usual level</b>: average of the last 3"),
            (en(row["btc_lag1"], 2), "last auction"),
            (
                escape(ad.amount(row["offering_amt"], bool(row["offering_estimated"]))),
                f"on offer ({escape(size_note)})",
            ),
            (en(row["vix"], 0), "VIX, market stress (20 = average)"),
            (
                en(yield_move * 100, 0, sign=True, suffix=" bp") if pd.notna(yield_move) else "–",
                "yield move since announced",
            ),
        ]
    )
    + "</div>",
    unsafe_allow_html=True,
)

with ui.box("game_chart", f"Recent {title.split(' (')[0]} auctions"):
    ui.chart(history_chart(row, answered), height=280)

if not answered:
    st.markdown(
        f'<div class="tr-question">Will the bid-to-cover land higher or lower than'
        f" {en(row['mean3'], 2)}?</div>",
        unsafe_allow_html=True,
    )
    with st.container(key="game_answer"):
        higher, lower = st.columns(2)
    picked = None
    if higher.button(
        "Higher", icon=":material/arrow_upward:", type="primary", width="stretch", key="call_up"
    ):
        picked = ad.UP
    if lower.button(
        "Lower", icon=":material/arrow_downward:", type="primary", width="stretch", key="call_down"
    ):
        picked = ad.DOWN
    if picked is not None:
        results.append(ad.game_round(picked, row))
        game["show_answer"] = True
        st.rerun()
else:
    result = results[step]
    side = "above" if result["truth"] == ad.UP else "below"
    stamp = "You beat the model" if not result["model_right"] else "Right!"
    headline = (
        f'<div class="tr-verdict tr-up">{stamp}</div>'
        if result["you_right"]
        else '<div class="tr-verdict tr-down">Wrong</div>'
    )
    model_line = (
        f"The model said <b>{WORDS[result['model']]}</b> (forecast"
        f" {en(row['prediction'], 2)}): {verdict_tag(result['model_right'])}."
    )
    st.markdown(
        ui.panel(
            "The answer",
            f'<div class="tr-body">{headline}<p>The auction drew <b>{en(row["actual"], 2)}</b>,'
            f" {side} its usual level of {en(row['mean3'], 2)}. {model_line}</p></div>",
        ),
        unsafe_allow_html=True,
    )
    if game.pop("show_answer", False):
        # Sur téléphone, la réponse s'affiche sous le graphique, hors de l'écran : on y descend.
        # Plusieurs fois, car le graphique, dessiné après, décale la page.
        st.html(
            "<script>const show = () => document.querySelector('.tr-verdict')"
            "?.closest('.tr-panel')?.scrollIntoView({block: 'start'});"
            " [50, 400, 1000, 2000].forEach((ms) => setTimeout(show, ms));</script>",
            unsafe_allow_javascript=True,
        )
    ui.arena_link(row["cusip"], row["auction_date"], "Replay this auction in the Arena")
    last = step + 1 >= len(rounds)
    if st.button(
        "See my score" if last else "Next auction",
        icon=":material/flag:" if last else ":material/arrow_forward:",
        type="primary",
    ):
        game["step"] += 1
        st.rerun()

if st.button("Start over", icon=":material/replay:", type="tertiary"):
    new_game()
    st.rerun()
