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
NARROW = 400  # dessin des téléphones : même hauteur, textes plus grands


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
    def __init__(self, lot: Lot, width: int = WIDTH) -> None:
        self.width = width
        values = [*lot.last3, *lot.votes.values(), lot.low, lot.high, lot.actual, lot.usual]
        room = (max(values) - min(values)) * 0.12 or 0.1
        self.low, self.high = min(values) - room, max(values) + room

    def x(self, value: float) -> float:
        return LEFT + (value - self.low) / (self.high - self.low) * (self.width - LEFT - RIGHT)

    def inside(self, value: float) -> float:
        """Place d'un texte centré sur la valeur, sans sortir du dessin."""
        return min(max(self.x(value), 62), self.width - 62)


def _text(x: float, y: float, text: str, css: str, anchor: str = "middle") -> str:
    return f'<text x="{x:.1f}" y="{y}" class="{css}" text-anchor="{anchor}">{escape(text)}</text>'


def _layers(lot: Lot, axis: _Axis) -> list[str]:
    step = 1 if axis.width == WIDTH else max(1, round((axis.high - axis.low) * 10 / 4))
    ticks = "".join(
        f'<line x1="{axis.x(t / 10):.1f}" x2="{axis.x(t / 10):.1f}" y1="{AXIS}" y2="{AXIS + 5}"'
        f' class="st-axis"/>' + _text(axis.x(t / 10), AXIS + 20, f"{t / 10:.1f}×", "st-tick")
        for t in range(int(axis.low * 10) + 1, int(axis.high * 10) + 1, step)
    )
    ruler = f'<line x1="{LEFT}" x2="{axis.width - RIGHT}" y1="{AXIS}" y2="{AXIS}" class="st-axis"/>'
    x_usual, x_forecast, x_actual = map(axis.x, (lot.usual, lot.forecast, lot.actual))
    dots = "".join(
        f'<circle cx="{axis.x(v):.1f}" cy="{AXIS - 14}" r="6" class="st-past"/>' for v in lot.last3
    )
    usual = (
        f'<line x1="{x_usual:.1f}" x2="{x_usual:.1f}" y1="30" y2="{AXIS}" class="st-usual"/>'
        + _text(axis.inside(lot.usual), 20, f"usual {en(lot.usual, 2)}", "st-label")
    )
    votes = "".join(
        f'<circle cx="{axis.x(v):.1f}" cy="{44 + 20 * i}" r="5" class="st-vote"/>'
        + (
            _text(axis.x(v) + 11, 48 + 20 * i, name, "st-small", "start")
            if axis.x(v) < axis.width * 0.55 or axis.width == WIDTH
            else _text(axis.x(v) - 11, 48 + 20 * i, name, "st-small", "end")
        )
        for i, (name, v) in enumerate(lot.votes.items())
    )
    band = (
        f'<rect x="{axis.x(lot.low):.1f}" width="{axis.x(lot.high) - axis.x(lot.low):.1f}" y="78"'
        ' height="26" rx="3" class="st-band"/>'
        f'<path d="M{x_forecast:.1f} 79 l12 12 l-12 12 l-12 -12 z" class="st-forecast"/>'
        + _text(axis.inside(lot.forecast), 68, f"forecast {en(lot.forecast, 2)}", "st-label")
        + _text(axis.x(lot.low), 122, en(lot.low, 2), "st-small")
        + _text(axis.x(lot.high), 122, en(lot.high, 2), "st-small")
    )
    result = (
        f'<line x1="{x_actual:.1f}" x2="{x_actual:.1f}" y1="44" y2="{AXIS}" class="st-result"/>'
        f'<circle cx="{x_actual:.1f}" cy="91" r="9" class="st-hit"/>'
        + _text(axis.inside(lot.actual), 38, f"result {en(lot.actual, 2)}", "st-label st-win")
    )
    return [ruler + ticks, dots + usual, votes, band, result]


def _picture(front: list[str], back: list[str], label: str, width: int) -> str:
    css = "tr-wide" if width == WIDTH else "tr-narrow"
    return (
        f'<svg viewBox="0 0 {width} {HEIGHT}" class="tr-scene-svg {css}" role="img"'
        f' aria-label="{escape(label)}">'
        f'<g class="st-back">{"".join(back)}</g>{"".join(front)}</svg>'
    )


def _drawings(lot: Lot, width: int) -> list[str]:
    """Les cinq dessins, à la largeur demandée."""
    axis = _Axis(lot, width)
    ruler, usual, votes, band, result = _layers(lot, axis)
    question = _text(width / 2, 100, "?", "st-question")
    layers = [
        ([ruler, question], [], "An empty scale"),
        ([ruler, usual], [], "Last 3 results and their average"),
        ([ruler, votes], [usual], "The forecast of each of the 5 models"),
        ([ruler, band], [usual], "The forecast and its likely range"),
        ([ruler, band, result], [usual], "The result next to the forecast"),
    ]
    return [_picture(front, back, label, width) for front, back, label in layers]


def scenes(lot: Lot) -> str:
    """Les cinq scènes, en HTML (une grille par scène : le texte, puis le dessin)."""
    drawings = [_drawings(lot, width) for width in (WIDTH, NARROW)]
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
         " dollar sold?"),
        ("The usual level", f"The last 3 auctions averaged {en(lot.usual, 2)}. That is the number"
         " to beat."),
        ("Five models vote", "Each one learned from every auction since 2009, using only what was"
         " public the evening before."),
        ("One forecast, one range", f"Their average is {en(lot.forecast, 2)}. {lot.chance_text}"),
        ("The result", f"{en(lot.actual, 2)}. {ending}"),
    ]  # fmt: skip
    return (
        '<div class="tr-story">'
        + "".join(
            f'<div class="tr-scene"><div><div class="tr-step-n">{i + 1:02d}</div>'
            f'<div class="tr-step-title">{escape(title)}</div>'
            f'<div class="tr-scene-text">{escape(text)}</div></div>'
            f"{''.join(drawing[i] for drawing in drawings)}</div>"
            for i, (title, text) in enumerate(steps)
        )
        + "</div>"
    )
