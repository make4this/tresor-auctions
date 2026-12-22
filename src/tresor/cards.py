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


def chance(below: float, percent: bool = False) -> tuple[str, str, str]:
    """(côté, « 7 in 10 », « fewer bids ») ; côté vide si la chance n'est pas connue.
    Avec `percent` (mode Finance) : « 70% » au lieu de « 7 in 10 »."""
    if pd.isna(below):
        return "", "–", "no chance yet"
    tenths, _ = ad.chance_words(below)
    number = f"{tenths * 10}%" if percent else f"{tenths} in 10"
    if tenths == 5:
        return "even", number, "a coin toss"
    side, words = ("weak", "fewer bids") if below > 0.5 else ("strong", "more bids")
    return side, number, words


ARROWS = {"weak": "▼ ", "strong": "▲ "}  # la couleur seule ne suffit pas à tout le monde


def chance_text(below: float, percent: bool = False) -> str:
    """« ▼ 8 in 10 fewer » (« ▼ 80% fewer » en mode Finance), en couleur, pour un tableau."""
    side, number, words = chance(below, percent)
    if side in ("", "even"):
        return "–" if not side else '<span class="tr-flat">coin toss</span>'
    css = "tr-down" if side == "weak" else "tr-up"
    word = words.split()[0]  # sur téléphone, la flèche et la couleur suffisent
    hidden = f'<span class="tr-wide-only"> {word}</span>'
    return f'<span class="{css}">{ARROWS[side]}{number}{hidden}</span>'


def outlook(chances: pd.Series) -> str:
    """« Next 12 auctions: 5 lean to fewer bids, 4 to more, 3 too close to call. »"""
    sides = [chance(value)[0] for value in chances]
    fewer, more = sides.count("weak"), sides.count("strong")
    close = len(sides) - fewer - more
    return (
        f"Next {len(sides)} auctions: {fewer} lean to fewer bids, {more} to more,"
        f" {close} too close to call."
    )


def surprise(error: float, past: pd.Series) -> str:
    """Un écart rare se dit : « Bigger miss than 9 in 10 before » ; sinon, rien."""
    if len(past) < 20 or pd.isna(error):
        return ""
    share = float((past < abs(error)).mean())
    return f"A bigger miss than {share * 100:.0f}% of past ones." if share >= 0.8 else ""


def results(latest: pd.DataFrame, past: pd.DataFrame, tags: dict[str, str]) -> str:
    """Les derniers résultats, un bloc chacun. `latest` : lignes de app_data.live_results,
    avec `grade` ; `past` : erreurs passées (intervals.errors) ; `tags` : note -> pastille."""
    blocks = []
    for item in latest.itertuples():
        kind, _ = RESULT_WORDS[ad.closer(item.error, item.bench_error, 2)]
        verdict = {
            "win": "✓ Forecast closer than usual",
            "loss": "✗ Usual level was closer",
            "tie": "= Tie with the usual level",
        }[kind]
        label = ad.MATURITY_LABELS.get(item.maturity_bucket, item.maturity_bucket)
        note = surprise(item.error, past.loc[past["family"] == item.family, "error"])
        day = pd.Timestamp(item.auction_date)
        blocks.append(
            f'<div class="tr-result"><div class="tr-result-head"><div><b>{escape(label)}</b>'
            f"<small>{day:%a}, {day:%b} {day.day}</small></div>{tags.get(item.grade, '')}</div>"
            f'<div class="tr-result-value">{en(item.actual, 2)}</div>'
            f"<div>Forecast <b>{en(item.pred, 2)}</b> · Usual"
            f" <b>{en(item.bench_mean3, 2)}</b></div>"
            f'<div class="tr-result-{kind}">{verdict}</div>'
            + (f"<small>{note}</small>" if note else "")
            + "</div>"
        )
    return f'<div class="tr-results">{"".join(blocks)}</div>'


def live_score(live: pd.DataFrame) -> str:
    """Score en direct depuis le début : forecast 20, usual 17, ties 3."""
    counts = [ad.closer(e, b, 2) for e, b in zip(live["error"], live["bench_error"], strict=True)]
    first = pd.Timestamp(live["auction_date"].min())
    return (
        f"All {len(live)} live results since {first:%B %Y}: forecast closer"
        f" <b>{counts.count(ad.FORECAST)}</b> times, usual level"
        f" <b>{counts.count(ad.LAST3)}</b>, ties <b>{counts.count(ad.TIE)}</b>."
    )


def row(auction: pd.Series, past: Sequence[float], effects: pd.Series | None,
        today: pd.Timestamp, percent: bool = False) -> str:  # fmt: skip
    """Une enchère : la ligne, et le détail qu'un clic ouvre."""
    side, number, words = chance(auction.get("chance_below", float("nan")), percent)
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
        f'<span class="tr-lot-chance"><b>{number}</b>'
        f"<small>{ARROWS.get(side, '')}{words}</small></span>"
        f'</summary><div class="tr-lot-more">{detail}</div></details>'
    )


def rows(upcoming: pd.DataFrame, history: pd.DataFrame, effects: dict[str, pd.Series],
         today: pd.Timestamp, percent: bool = False) -> str:  # fmt: skip
    """Toutes les enchères annoncées. `history` : bid-to-cover passés (app_data.btc_history)."""
    past = {
        bucket: list(part["btc"].tail(8)) for bucket, part in history.groupby("maturity_bucket")
    }
    lots = "".join(
        row(
            item,
            past.get(item["maturity_bucket"], []),
            effects.get(str(item["cusip"])),
            today,
            percent,
        )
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
        marks.append(
            f'<span class="tr-form-{kind}" title="{label}" role="img" aria-label="{label}"></span>'
        )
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
/* Derniers résultats : un bloc par adjudication, la note de demande en haut à droite. */
.tr-results {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); }}
.tr-result {{ padding: 0.5rem 1rem 0.9rem 1rem; color: {t.INK_SOFT}; font-size: 0.86rem;
  line-height: 1.5; }}
.tr-result + .tr-result {{ border-left: 1px solid {t.RULE}; }}
.tr-result b {{ color: {t.INK}; font-variant-numeric: tabular-nums; }}
.tr-result small {{ display: block; color: {t.INK_SOFT}; font-size: 0.8rem; }}
.tr-result-head {{ display: flex; justify-content: space-between; align-items: flex-start; }}
.tr-result-head b {{ font-size: 1.02rem; }}
.tr-result-value {{ font-size: 2rem; font-weight: 600; line-height: 1.25; color: {t.INK};
  font-variant-numeric: tabular-nums; }}
.stApp .tr-result-win {{ color: {t.UP}; }} .stApp .tr-result-loss {{ color: {t.ALERT}; }}
.tr-grade {{ display: inline-grid; place-items: center; min-width: 1.9rem; height: 1.9rem;
  font-weight: 700; font-size: 1rem; border: 2px solid currentColor; line-height: 1; }}
td .tr-grade {{ min-width: 1.5rem; height: 1.5rem; font-size: 0.82rem; }}
.stApp .tr-grade-a, .stApp .tr-grade-b {{ color: {t.UP}; }}
.stApp .tr-grade-c {{ color: {t.INK_SOFT}; }}
.stApp .tr-grade-d, .stApp .tr-grade-f {{ color: {t.ALERT}; }}
/* Accueil : la question en grand, une phrase d'explication. */
.tr-lead {{ margin: 0.2rem 0 1.1rem 0; }}
.stApp .tr-lead h1 {{ font-size: 2.1rem !important; line-height: 1.12 !important;
  margin: 0 0 0.35rem 0; padding: 0 !important; }}
.tr-lead p {{ margin: 0; color: {t.INK_SOFT}; font-size: 0.95rem !important; }}
/* En-tête et largeurs intermédiaires : le bouton de droite n'est jamais coupé. */
@media (min-width: 641px) {{
  .st-key-topbar [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; }}
  .st-key-topbar [data-testid="stColumn"]:first-child {{ flex: 1 1 0 !important;
    min-width: 0 !important; }}
  .st-key-topbar [data-testid="stColumn"]:last-child {{ flex: 0 0 auto !important;
    width: auto !important; min-width: 11rem !important; }}
}}
@media (max-width: 1100px) {{
  .st-key-home_grid [data-testid="stHorizontalBlock"]:has(.st-key-panel_gaps) {{
    flex-wrap: wrap; }}
  .st-key-home_grid [data-testid="stHorizontalBlock"]:has(.st-key-panel_gaps)
    > [data-testid="stColumn"] {{ flex: 1 1 100% !important; min-width: 100% !important; }}
}}
[class*="st-key-panel"] .tr-small {{ padding-bottom: 0.6rem; }}
table.tr-table th, table.tr-table td {{ border-left: 0 !important; border-right: 0 !important; }}
/* Nombres et leurs en-têtes alignés à droite ensemble. */
table.tr-table th.tr-right {{ text-align: right !important; }}
/* Repère visible au clavier. */
.stApp a:focus-visible, .stApp summary:focus-visible, .stApp button:focus-visible {{
  outline: 2px solid {t.PRIMARY} !important; outline-offset: 2px; }}
/* Bas de page. */
.tr-footer {{ border-top: 1px solid {t.RULE}; margin-top: 1.6rem; padding: 1rem 0 0.4rem 0; }}
.tr-footer p {{ color: {t.MUTED}; font-size: 0.78rem !important; line-height: 1.5;
  margin: 0 0 0.25rem 0; }}
.tr-footer a {{ color: inherit; text-decoration: underline; }}
.tr-scene-svg.tr-narrow {{ display: none; }}
@media (max-width: 900px) {{
  .st-key-topnav.st-key-topnav {{ gap: 0.1rem !important; }}
  .st-key-topnav [data-testid="stPageLink"] a p {{ letter-spacing: 0.02em; }}
  .tr-scene {{ grid-template-columns: 1fr; padding: 1rem 0; }}
  .tr-scene-svg.tr-wide {{ display: none; }}
  .tr-scene-svg.tr-narrow {{ display: block; max-height: 320px; }}
  .tr-narrow .st-tick, .tr-narrow .st-small {{ font-size: 15px !important; }}
  .tr-narrow .st-label {{ font-size: 17px !important; }}
}}
@media (max-width: 640px) {{
  .tr-wide-only {{ display: none !important; }}
  .block-container {{ padding: 0.6rem 1rem 3rem 1rem !important; }}
  .st-key-stylebar.st-key-stylebar {{ margin: 0 !important; }}
  .tr-topline .tr-meta {{ font-size: 0.75rem !important; text-transform: none !important;
    letter-spacing: 0 !important; }}
  .stApp .tr-lead h1 {{ font-size: 1.45rem !important; }}
  .tr-lead {{ margin-bottom: 0.7rem; }}
  .tr-hero .tr-foot {{ display: none; }}
  .tr-result + .tr-result {{ border-left: 0; border-top: 1px solid {t.RULE}; }}
  table.tr-table th {{ white-space: normal !important; font-size: 0.72rem !important;
    letter-spacing: 0 !important; }}
  table.tr-table td, table.tr-table th {{ padding: 0.45rem 4px !important; }}
  /* Un tableau dans un volet dépliable : moins de marge, il tient sans défiler. */
  [data-testid="stExpander"] [data-testid="stExpanderDetails"] {{ padding-left: 4px !important;
    padding-right: 4px !important; }}
  [data-testid="stExpander"] .tr-panel {{ padding-left: 6px !important;
    padding-right: 6px !important; }}
  table.tr-table td, table.tr-table td.tr-right {{ font-size: 12px !important;
    letter-spacing: 0 !important; }}
  /* Cibles assez grandes pour le doigt. */
  .stApp [data-variant="segmented_control"], .stApp [data-variant="pills"],
  .stApp [data-testid="stPageLink"] a, .stApp [data-testid="stExpander"] summary,
  .stApp [data-testid="stMain"] button {{ min-height: 44px; }}
  /* Jeu : les deux réponses restent sous le pouce, côte à côte. */
  [data-testid="stLayoutWrapper"]:has(> .st-key-game_answer) {{ position: sticky; bottom: 0;
    z-index: 80; }}
  .st-key-game_answer {{ background: {navigation}; padding: 0.5rem 0; }}
  .st-key-game_answer [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important;
    gap: 0.6rem; }}
  .st-key-game_answer [data-testid="stColumn"] {{ min-width: 0 !important; }}
}}
@media (max-width: 640px) {{
  /* Téléphone : cinq onglets au plus, icône et nom, sur une seule ligne. « Data » reste
     accessible à la fin de « How it works ». */
  /* Le menu de Streamlit est masqué ; le bouton qui ouvre la barre latérale reste. */
  [data-testid="stToolbarActions"], [data-testid="stMainMenu"] {{ display: none; }}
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
  .st-key-topnav [data-testid="stPageLink"] a p {{ font-size: 0.72rem !important;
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
