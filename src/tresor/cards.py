"""Accueil : la liste des enchères de la semaine et la série des derniers résultats.

Chaque enchère est une ligne, comme un titre dans une application de bourse : ce qui est vendu,
la mini-courbe des dernières enchères et la chance annoncée en grand. Un clic l'ouvre sur place
(élément HTML <details>, sans recharger la page) et montre d'où vient la prévision.
"""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from types import ModuleType

import pandas as pd

from tresor import app_data as ad
from tresor.formats import en

RECENT = 10  # résultats montrés dans la série
RESULT_WORDS = {
    ad.FORECAST: ("win", "forecast closer"),
    ad.LAST3: ("loss", "usual level closer"),
    ad.TIE: ("tie", "tie"),
}


def when(day: pd.Timestamp, today: pd.Timestamp) -> str:
    """« Today », « Tomorrow », le jour de la semaine, puis la date au-delà de 6 jours."""
    days = (pd.Timestamp(day).normalize() - pd.Timestamp(today).normalize()).days
    if days == 0:
        return "Today"
    if days == 1:
        return "Tomorrow"
    return f"{day:%A}" if 1 < days < 7 else f"{day:%a}, {day:%b} {day.day}"


def sparkline(past: Sequence[float], usual: float, forecast: float) -> str:
    """Mini-courbe des dernières enchères, niveau habituel en pointillés, prévision en point."""
    values = [float(v) for v in past if pd.notna(v)]
    if not values or pd.isna(usual) or pd.isna(forecast):
        return ""
    low, high = min([*values, usual, forecast]), max([*values, usual, forecast])
    span = (high - low) or 1.0
    step = 100 / len(values)

    def y(value: float) -> float:
        return round(33 - (value - low) / span * 26, 1)

    points = " ".join(f"{i * step:.1f},{y(v)}" for i, v in enumerate(values))
    last = f"{(len(values) - 1) * step:.1f}"
    return (
        '<svg class="tr-spark" viewBox="-3 0 110 40" aria-hidden="true">'
        f'<line class="sp-usual" x1="0" x2="100" y1="{y(usual)}" y2="{y(usual)}"/>'
        f'<polyline class="sp-past" points="{points}"/>'
        f'<line class="sp-next" x1="{last}" y1="{y(values[-1])}" x2="100" y2="{y(forecast)}"/>'
        f'<circle class="sp-dot" cx="100" cy="{y(forecast)}" r="4"/></svg>'
    )


def chance(below: float) -> tuple[str, str, str]:
    """(côté, « 7 in 10 », « fewer bids ») ; côté vide si la chance n'est pas connue."""
    if pd.isna(below):
        return "", "–", "no chance yet"
    tenths, _ = ad.chance_words(below)
    if tenths == 5:
        return "even", "5 in 10", "a coin toss"
    side, words = ("weak", "fewer bids") if below > 0.5 else ("strong", "more bids")
    return side, f"{tenths} in 10", words


def row(auction: pd.Series, past: Sequence[float], effects: pd.Series | None,
        today: pd.Timestamp) -> str:  # fmt: skip
    """Une enchère : la ligne, et le détail qu'un clic ouvre."""
    side, number, words = chance(auction.get("chance_below", float("nan")))
    size = ad.amount(auction["offering_amt"], bool(auction["offering_estimated"]))
    title = auction["title"].removesuffix(" (reopening)")
    facts = [
        ("Forecast", en(auction["pred_btc"], 2)),
        ("Usual", en(auction["bench_mean3_btc"], 2)),
    ]
    low, high = auction.get("low_btc"), auction.get("high_btc")
    if low is not None and pd.notna(low) and pd.notna(high):
        facts.append(("Likely range", ad.range_text(low, high)))
    facts.append(("On offer", size))
    if effects is not None:
        facts += [
            (label, en(effects[key], 2, sign=True)) for key, label in ad.DRIVER_LABELS.items()
        ]
    detail = "".join(
        f"<div><span>{escape(name)}</span><b>{escape(value)}</b></div>" for name, value in facts
    )
    return (
        f'<details class="tr-lot tr-lot-{side or "none"}"><summary>'
        f'<span class="tr-lot-name"><b>{escape(title)}</b>'
        f"<small>{escape(when(auction['auction_date'], today))}<i> · {escape(size)}</i></small>"
        "</span>"
        f"{sparkline(past, auction['bench_mean3_btc'], auction['pred_btc'])}"
        f'<span class="tr-lot-chance"><b>{number}</b><small>{words}</small></span>'
        f'</summary><div class="tr-lot-more">{detail}</div></details>'
    )


def rows(upcoming: pd.DataFrame, history: pd.DataFrame, effects: dict[str, pd.Series],
         today: pd.Timestamp) -> str:  # fmt: skip
    """Toutes les enchères annoncées. `history` : bid-to-cover passés (app_data.btc_history)."""
    past = {
        bucket: list(part["btc"].tail(8)) for bucket, part in history.groupby("maturity_bucket")
    }
    lots = "".join(
        row(item, past.get(item["maturity_bucket"], []), effects.get(str(item["cusip"])), today)
        for _, item in upcoming.iterrows()
    )
    return f'<div class="tr-lots">{lots}</div>'


def form(live: pd.DataFrame) -> str:
    """Les derniers résultats en direct, du plus ancien au plus récent, un carré chacun."""
    recent = live.sort_values("auction_date", kind="stable").tail(RECENT)
    if recent.empty:
        return ""
    marks, wins = [], 0
    for item in recent.itertuples():
        verdict = ad.closer(item.error, item.bench_error, 2)
        kind, words = RESULT_WORDS[verdict]
        wins += verdict == ad.FORECAST
        label = f"{item.auction_date:%b} {item.auction_date.day}: {words}"
        marks.append(f'<span class="tr-form-{kind}" title="{label}" aria-label="{label}"></span>')
    return (
        f'<div class="tr-form"><div class="tr-form-marks">{"".join(marks)}</div>'
        f"<div>Closer than the usual level in <b>{wins} of the last {len(recent)}</b></div></div>"
    )


def css(t: ModuleType | object, navigation: str) -> str:
    """Style commun aux deux modes, avec les couleurs du thème `t` ; `navigation` est le fond
    du menu, qui reste collé en haut quand on descend."""
    return f"""
<style>
.tr-lots {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr));
  gap: 0 1.6rem; }}
.tr-lot {{ border-bottom: 1px solid {t.RULE}; }}
.tr-lot summary {{ list-style: none; cursor: pointer; display: grid; min-height: 62px;
  grid-template-columns: minmax(0, 1fr) 84px 5.4rem; gap: 0.7rem; align-items: center;
  padding: 0.35rem 0.3rem; }}
.tr-lot summary::-webkit-details-marker {{ display: none; }}
.tr-lot summary:hover, .tr-lot[open] summary {{ background: {t.RULE_SOFT}; }}
.tr-lot summary:focus-visible {{ outline: 2px solid {t.PRIMARY}; outline-offset: -2px; }}
.tr-lot b {{ font-variant-numeric: tabular-nums; }}
.tr-lot small {{ display: block; color: {t.INK_SOFT}; font-size: 0.78rem; line-height: 1.35;
  white-space: nowrap; }}
.tr-lot small i {{ font-style: normal; }}
.tr-lot-name b {{ font-size: 1.05rem; color: {t.INK}; }}
.tr-lot-chance {{ text-align: right; }}
.tr-lot-chance b {{ font-size: 1.1rem; color: {t.INK_SOFT}; white-space: nowrap; }}
.tr-lot-weak .tr-lot-chance b {{ color: {t.ALERT}; }}
.tr-lot-strong .tr-lot-chance b {{ color: {t.UP}; }}
.tr-spark {{ width: 84px; height: 34px; overflow: visible; }}
.tr-spark .sp-past {{ fill: none; stroke: {t.MUTED}; stroke-width: 2; stroke-linejoin: round; }}
.tr-spark .sp-usual {{ stroke: {t.MUTED}; stroke-width: 1; stroke-dasharray: 3 3; opacity: 0.7; }}
.tr-spark .sp-next {{ stroke: {t.INK_SOFT}; stroke-width: 2; stroke-dasharray: 2 3; }}
.tr-spark .sp-dot {{ fill: {t.INK_SOFT}; }}
.tr-lot-weak .sp-next {{ stroke: {t.ALERT}; }} .tr-lot-weak .sp-dot {{ fill: {t.ALERT}; }}
.tr-lot-strong .sp-next {{ stroke: {t.UP}; }} .tr-lot-strong .sp-dot {{ fill: {t.UP}; }}
.tr-lot-more {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem 0.8rem;
  padding: 0.6rem 0.3rem 0.8rem 0.3rem; font-size: 0.78rem; color: {t.INK_SOFT}; }}
.tr-lot-more span {{ display: block; }}
.tr-lot-more b {{ color: {t.INK}; font-size: 0.95rem; white-space: nowrap; }}
.tr-form {{ padding: 0.1rem 0.9rem 0.7rem 0.9rem; color: {t.INK_SOFT}; font-size: 0.88rem; }}
.tr-form b {{ color: {t.INK}; }}
.tr-form-marks {{ display: flex; gap: 5px; margin-bottom: 0.45rem; }}
.tr-form-marks span {{ flex: 0 1 26px; height: 26px; }}
.tr-form-win {{ background: {t.UP}; }}
.tr-form-loss {{ border: 2px solid {t.ALERT}; }}
.tr-form-tie {{ background: {t.RULE}; }}
/* Le menu reste visible quand on descend dans la page. */
[data-testid="stLayoutWrapper"]:has(> .st-key-topnav) {{ position: sticky; top: 0; z-index: 90; }}
.st-key-topnav {{ background: {navigation}; border-bottom: 1px solid {t.RULE}; }}
.st-key-topnav [data-testid="stPageLink"] a [data-testid="stIconMaterial"] {{ display: none; }}
.st-key-topnav [data-testid="stPageLink"] a {{ gap: 0; }}
.st-key-topbar.st-key-topbar {{ border-bottom: 0 !important; margin-bottom: 0; padding-bottom: 0; }}
.tr-welcome, .st-key-topnav + * {{ margin-top: 0.4rem; }}
@media (max-width: 640px) {{
  /* Téléphone : cinq onglets au plus, icône et nom, sur une seule ligne. « Data » reste
     accessible à la fin de « How it works ». */
  [data-testid="stToolbar"] {{ display: none; }}
  .st-key-topnav.st-key-topnav {{ flex-wrap: nowrap !important; gap: 0 !important;
    padding: 0 !important; }}
  .st-key-topnav > [data-testid="stLayoutWrapper"] {{ flex: 1 1 0 !important;
    min-width: 0 !important; }}
  .st-key-topnav [class*="st-key-nav_"] {{ width: 100% !important; }}
  .st-key-topnav [class*="st-key-nav_"] [data-testid="stElementContainer"],
  .st-key-topnav [data-testid="stPageLink"], .st-key-topnav [data-testid="stPageLink"] a {{
    width: 100% !important; }}
  .st-key-topnav [data-testid="stPageLink"] a {{ flex-direction: column; gap: 0.1rem;
    align-items: center; justify-content: center; min-height: 56px; padding: 0.3rem 0 !important; }}
  .st-key-topnav [data-testid="stPageLink"] a [data-testid="stIconMaterial"] {{
    display: inline-block; font-size: 1.4rem !important; line-height: 1 !important;
    font-family: "Material Symbols Rounded" !important; letter-spacing: normal !important;
    text-transform: none !important; }}
  .st-key-topnav [data-testid="stPageLink"] a > * {{ height: auto !important;
    flex: 0 0 auto !important; line-height: 1 !important; overflow: visible !important; }}
  .st-key-topnav [data-testid="stPageLink"] a p {{ font-size: 0.64rem !important;
    letter-spacing: 0 !important; text-transform: none !important; line-height: 1.15;
    text-align: center; white-space: normal !important; }}
  .st-key-topnav > [data-testid="stLayoutWrapper"]:has([class*="_donnees"]),
  .st-key-topnav > [data-testid="stLayoutWrapper"]:has(> :empty) {{ display: none; }}
  .st-key-topnav [data-testid="stPageLink"] a > span:first-child {{ display: block;
    height: 1.5rem !important; }}
  .st-key-topnav [data-testid="stMarkdownContainer"] {{ margin: 0 !important; }}
  .tr-stat .tr-value {{ font-size: 1.45rem !important; white-space: nowrap; }}
  .tr-stats.tr-three .tr-value {{ font-size: 1.2rem !important; }}
  .tr-lots {{ grid-template-columns: 1fr; }}
  .tr-lot summary {{ grid-template-columns: minmax(0, 1fr) 72px 5.4rem; }}
  .tr-spark {{ width: 72px; }}
  .tr-lot small i {{ display: none; }}
}}
</style>
"""
