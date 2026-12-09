"""Page « Beat the model » : un jeu. Le visiteur voit une vraie enchère passée de notes ou de
bonds avec ce qui était connu la veille, devine le bid-to-cover, puis découvre le résultat et la
prévision que le modèle avait faite à l'époque. Dix enchères par partie.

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
from tresor.formats import en

YOU_COLOUR, MODEL_COLOUR = ui.PRIMARY, "#B7791F"
WINNER_TEXT = {
    ad.GAME_YOU: '<span class="tr-up"><b>You win this round.</b></span>',
    ad.GAME_MODEL: '<span class="tr-down"><b>The model wins this round.</b></span>',
    ad.GAME_TIE: "<b>A tie.</b>",
}

pool = ad.game_pool(
    ui.parquet("backtest_predictions.parquet"), ui.parquet("features.parquet", folder="clean")
)
auctions = ui.parquet("auctions.parquet", folder="clean")


def new_game() -> None:
    st.session_state["game"] = {"seed": secrets.randbelow(2**31), "step": 0, "results": []}


ui.page_header(
    "Beat the model",
    "Ten real Treasury auctions from 2014-2026, one at a time. You see what was known the"
    " evening before; you guess the <b>bid-to-cover</b> (dollars bid for each dollar sold)."
    " Then the result comes out, with the forecast CoverCast's model made at the time, having"
    " learned only from earlier auctions. Closest wins the round.",
)

if pool.empty:
    ui.small("The game appears once the models have been tested.")
    st.stop()
if "game" not in st.session_state:
    new_game()
game = st.session_state["game"]
rounds = ad.game_draw(pool, game["seed"])
results = game["results"]
summary = ad.game_summary(results)

# --- Tableau des scores ------------------------------------------------------------------------
step = game["step"]
played = len(results)
st.markdown(
    ui.stats(
        [
            (f"{min(step + 1, len(rounds))} / {len(rounds)}", "auction"),
            (en(summary["wins"], 0), "rounds won by <b>you</b>"),
            (en(summary["losses"], 0), "rounds won by <b>the model</b>"),
            (en(summary["ties"], 0), "ties"),
        ]
    ),
    unsafe_allow_html=True,
)


def history_chart(row: pd.Series, guess: float | None) -> go.Figure:
    """Les derniers bid-to-cover de la maturité ; après la réponse, le résultat, la prévision du
    modèle et celle du joueur à la date de l'enchère."""
    past = ad.game_history(auctions, row)
    figure = go.Figure()
    figure.add_scatter(
        x=past["auction_date"], y=past["btc"], mode="lines+markers", name="Previous auctions",
        line={"color": ui.INK, "width": 2}, marker={"size": 8, "color": ui.INK},
        hovertemplate="%{x|%b %d, %Y}: %{y:.2f}<extra></extra>",
    )  # fmt: skip
    if guess is not None:
        # Les trois points sont posés à quelques jours d'écart, pour ne pas se cacher l'un
        # l'autre quand les valeurs sont proches ; le résultat est à la date de l'enchère.
        week = pd.Timedelta(days=7)
        points = (
            ("Model", row["prediction"], MODEL_COLOUR, "diamond", -week),
            ("You", guess, YOU_COLOUR, "circle", week),
            ("Result", row["actual"], ui.INK, "star", pd.Timedelta(0)),
        )
        for name, value, colour, symbol, shift in points:
            figure.add_scatter(
                x=[row["auction_date"] + shift], y=[value], mode="markers", name=name,
                marker={"size": 14, "color": colour, "symbol": symbol,
                        "line": {"color": ui.CARD, "width": 2}},
                hovertemplate=f"{name}: %{{y:.2f}}<extra></extra>",
            )  # fmt: skip
    else:
        figure.add_vline(x=row["auction_date"], line={"color": ui.MUTED, "dash": "dot", "width": 1})
    figure.update_yaxes(title="Bid-to-cover", tickformat=".2f")
    figure.update_layout(showlegend=True)
    return figure


# --- Fin de partie ------------------------------------------------------------------------------
if step >= len(rounds):
    played_rows = [
        [
            escape(ad.auction_title(row["maturity_bucket"], row["family"], row["is_reopening"])),
            escape(ui.date_en(row["auction_date"])),
            en(result["guess"], 2),
            en(row["prediction"], 2),
            f"<b>{en(row['actual'], 2)}</b>",
            {
                ad.GAME_YOU: ("You", "tr-up"),
                ad.GAME_MODEL: ("Model", "tr-down"),
                ad.GAME_TIE: ("Tie", ""),
            }[result["winner"]],
        ]
        for (_, row), result in zip(rounds.iterrows(), results, strict=True)
    ]
    st.markdown(
        ui.panel(
            escape(summary["verdict"]),
            ui.stats(
                [
                    (en(summary["you"], 2), "your average miss, in bid-to-cover"),
                    (en(summary["model"], 2), "the model's average miss"),
                    (
                        en(summary["rule"], 2),
                        "average miss of the simple rule (average of the last 3 auctions)",
                    ),
                ],
                three=True,
            )
            + ui.table(
                ["Auction", "Date", "You", "Model", "Result", "Closest"],
                played_rows,
                right={2, 3, 4},
            ),
            "The starting value of each guess is the simple rule: keeping it often ties or"
            " beats the model, because the model's edge is small (a few hundredths of"
            " bid-to-cover on average). Over ten auctions, luck matters as much as skill.",
        ),
        unsafe_allow_html=True,
    )
    if st.button("Play again", icon=":material/replay:", type="primary"):
        new_game()
        st.rerun()
    ui.next_step(
        "vues/fiabilite.py",
        "Does it work?",
        "How the model does over 12 years of auctions, not just ten.",
    )
    st.stop()

# --- La manche en cours -------------------------------------------------------------------------
row = rounds.iloc[step]
answered = played > step
result = results[step] if answered else None
title = ad.auction_title(row["maturity_bucket"], row["family"], row["is_reopening"])
size_change = float(row["offering_change"])
size_text = (
    "first auction of its kind"
    if pd.isna(size_change)
    else f"{en(np.expm1(size_change) * 100, 0, sign=True)}% vs the previous one"
)
clues = ui.stats(
    [
        (en(row["btc_lag1"], 2), "bid-to-cover at the last auction of this maturity"),
        (
            en(row["mean3"], 2),
            f"average of the last 3 ({en(row['btc_lag3'], 2)}, {en(row['btc_lag2'], 2)},"
            f" {en(row['btc_lag1'], 2)})",
        ),
        (
            escape(ad.amount(row["offering_amt"], bool(row["offering_estimated"]))),
            f"on offer, {escape(size_text)}",
        ),
        (en(row["vix"], 1), "VIX, the stock market's fear gauge (20 is average)"),
        (
            en(row["rate_chg_since_announce"] * 100, 0, sign=True, suffix=" bp"),
            f"move in the yield since the auction was announced (now {en(row['rate_level'], 2)}%)",
        ),
    ]
)
st.markdown(
    f'<div class="tr-hero"><div class="tr-kicker">Auction {step + 1} of {len(rounds)}</div>'
    f'<div class="tr-when">{escape(title)}</div>'
    f'<div class="tr-what">{escape(ui.date_en(row["auction_date"]))}</div></div>',
    unsafe_allow_html=True,
)
st.markdown(
    ui.panel(
        "What was known the evening before",
        clues,
        "A higher bid-to-cover means stronger demand. A bigger auction, a jump in yields or"
        " a nervous market tend to weigh on it; the last results are the best single clue.",
    ),
    unsafe_allow_html=True,
)

with ui.box("game_chart", f"Recent {title.split(' (')[0]} auctions"):
    ui.chart(history_chart(row, result["guess"] if result else None), height=320)

if not answered:
    with st.form(f"guess_{game['seed']}_{step}", border=False):
        guess = st.number_input(
            "Your bid-to-cover guess",
            min_value=1.0,
            max_value=6.0,
            value=round(float(row["mean3"]), 2),
            step=0.01,
            format="%.2f",
            help="Starts at the average of the last 3 auctions: move it if you think demand"
            " will be stronger or weaker.",
        )
        if st.form_submit_button("Lock in my guess", icon=":material/lock:", type="primary"):
            results.append(ad.game_round(float(guess), row))
            st.rerun()
else:
    st.markdown(
        ui.panel(
            "The result",
            f'<p class="tr-intro">{WINNER_TEXT[result["winner"]]} The auction drew'
            f" <b>{en(row['actual'], 2)}</b>.</p>"
            + ui.table(
                ["", "Guess", "Miss"],
                [
                    ["You", en(result["guess"], 2), en(result["you"], 2)],
                    [
                        "Model (forecast made at the time)",
                        en(row["prediction"], 2),
                        en(result["model"], 2),
                    ],
                    ["Simple rule (last-3 average)", en(row["mean3"], 2), en(result["rule"], 2)],
                ],  # fmt: skip
                right={1, 2},
            ),
        ),
        unsafe_allow_html=True,
    )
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
