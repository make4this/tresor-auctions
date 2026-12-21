"""« How it works » en cinq scènes, sur une vraie enchère : le même axe à chaque scène, auquel
s'ajoute une couche (niveau habituel, vote des 5 modèles, fourchette, résultat)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from html import escape

import pandas as pd

from tresor import models as md
from tresor.formats import en

WIDTH, HEIGHT, LEFT, RIGHT, AXIS = 720, 190, 40, 40, 158


@dataclass(frozen=True)
class Lot:
    """L'enchère racontée : tout ce qu'il faut pour dessiner les cinq scènes."""

    title: str  # « 30-year bond »
    day: str  # « Thu, Dec 10 »
    size: str  # « $22bn »
    last3: Sequence[float]
    usual: float
    votes: dict[str, float]  # nom du modèle -> prévision
    forecast: float
    low: float
    high: float
    chance_text: str
    actual: float


def pick(tracking: pd.DataFrame) -> pd.DataFrame:
    """Les lignes (5 modèles et moyenne) de la dernière enchère de notes ou bonds réalisée."""
    done = tracking[
        (tracking["family"] == "nominal_coupon")
        & (tracking["target"] == "btc")
        & (tracking["status"] == "realisee")
    ].dropna(subset=["actual", "pred", "bench_mean3"])
    for _, rows in reversed(list(done.groupby(["auction_date", "cusip"]))):
        if {*md.MODEL_NAMES, md.ENSEMBLE} <= set(rows["model"]):
            return rows.set_index("model")
    return done.iloc[:0]


class _Axis:
    def __init__(self, lot: Lot) -> None:
        values = [*lot.last3, *lot.votes.values(), lot.low, lot.high, lot.actual, lot.usual]
        room = (max(values) - min(values)) * 0.12 or 0.1
        self.low, self.high = min(values) - room, max(values) + room

    def x(self, value: float) -> float:
        return LEFT + (value - self.low) / (self.high - self.low) * (WIDTH - LEFT - RIGHT)


def _text(x: float, y: float, text: str, css: str, anchor: str = "middle") -> str:
    return f'<text x="{x:.1f}" y="{y}" class="{css}" text-anchor="{anchor}">{escape(text)}</text>'


def _layers(lot: Lot, axis: _Axis) -> list[str]:
    ticks = "".join(
        f'<line x1="{axis.x(t / 10):.1f}" x2="{axis.x(t / 10):.1f}" y1="{AXIS}" y2="{AXIS + 5}"'
        f' class="st-axis"/>' + _text(axis.x(t / 10), AXIS + 20, f"{t / 10:.1f}×", "st-tick")
        for t in range(int(axis.low * 10) + 1, int(axis.high * 10) + 1)
    )
    ruler = f'<line x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{AXIS}" y2="{AXIS}" class="st-axis"/>'
    x_usual, x_forecast, x_actual = map(axis.x, (lot.usual, lot.forecast, lot.actual))
    dots = "".join(
        f'<circle cx="{axis.x(v):.1f}" cy="{AXIS - 14}" r="6" class="st-past"/>' for v in lot.last3
    )
    usual = (
        f'<line x1="{x_usual:.1f}" x2="{x_usual:.1f}" y1="30" y2="{AXIS}" class="st-usual"/>'
        + _text(x_usual, 20, f"usual {en(lot.usual, 2)}", "st-label")
    )
    votes = "".join(
        f'<circle cx="{axis.x(v):.1f}" cy="{44 + 20 * i}" r="5" class="st-vote"/>'
        + _text(axis.x(v) + 11, 48 + 20 * i, name, "st-small", "start")
        for i, (name, v) in enumerate(lot.votes.items())
    )
    band = (
        f'<rect x="{axis.x(lot.low):.1f}" width="{axis.x(lot.high) - axis.x(lot.low):.1f}" y="78"'
        ' height="26" rx="3" class="st-band"/>'
        f'<path d="M{x_forecast:.1f} 79 l12 12 l-12 12 l-12 -12 z" class="st-forecast"/>'
        + _text(x_forecast, 68, f"forecast {en(lot.forecast, 2)}", "st-label")
        + _text(axis.x(lot.low), 122, en(lot.low, 2), "st-small")
        + _text(axis.x(lot.high), 122, en(lot.high, 2), "st-small")
    )
    result = (
        f'<line x1="{x_actual:.1f}" x2="{x_actual:.1f}" y1="44" y2="{AXIS}" class="st-result"/>'
        f'<circle cx="{x_actual:.1f}" cy="91" r="9" class="st-hit"/>'
        + _text(x_actual, 38, f"result {en(lot.actual, 2)}", "st-label st-win")
    )
    return [ruler + ticks, dots + usual, votes, band, result]


def _picture(front: list[str], back: list[str], label: str) -> str:
    return (
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" class="tr-scene-svg" role="img"'
        f' aria-label="{escape(label)}">'
        f'<g class="st-back">{"".join(back)}</g>{"".join(front)}</svg>'
    )


def scenes(lot: Lot) -> str:
    """Les cinq scènes, en HTML (une grille par scène : le texte, puis le dessin)."""
    axis = _Axis(lot)
    ruler, usual, votes, band, result = _layers(lot, axis)
    question = _text(WIDTH / 2, 100, "?", "st-question")
    closer = abs(lot.actual - lot.forecast) - abs(lot.actual - lot.usual)
    ending = (
        "The forecast landed closer than the usual level."
        if closer < -0.005
        else "This time, the usual level landed closer."
        if closer > 0.005
        else "A tie with the usual level."
    )
    steps = [
        (f"{lot.size} for sale", f"{lot.title}, {lot.day}. How many dollars will be bid for each"
         " dollar sold?", _picture([ruler, question], [], "An empty scale")),
        ("The usual level", f"The last 3 auctions averaged {en(lot.usual, 2)}. That is the number"
         " to beat.", _picture([ruler, usual], [], "Last 3 results and their average")),
        ("Five models vote", "Each one learned from every auction since 2009, using only what was"
         " public the evening before.",
         _picture([ruler, votes], [usual], "The forecast of each of the 5 models")),
        ("One forecast, one range", f"Their average is {en(lot.forecast, 2)}. {lot.chance_text}",
         _picture([ruler, band], [usual], "The forecast and its likely range")),
        ("The result", f"{en(lot.actual, 2)}. {ending}",
         _picture([ruler, band, result], [usual], "The result next to the forecast")),
    ]  # fmt: skip
    return (
        '<div class="tr-story">'
        + "".join(
            f'<div class="tr-scene"><div><div class="tr-step-n">{i:02d}</div>'
            f'<div class="tr-step-title">{escape(title)}</div>'
            f'<div class="tr-scene-text">{escape(text)}</div></div>{drawing}</div>'
            for i, (title, text, drawing) in enumerate(steps, start=1)
        )
        + "</div>"
    )
