"""Éléments communs aux pages de l'application Streamlit (textes affichés en anglais)."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import runpy
import sys
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit.errors import StreamlitAPIException

from tresor import app_data as ad
from tresor import arena, cards, exports, grades, live, pixels, rules, sidebar
from tresor import intervals as iv
from tresor import journal_theme as jt
from tresor.config import CLEAN_DIR, GITHUB_REPOSITORY, NEW_YORK_TZ, OUTPUT_DIR, SIGNAL_THRESHOLD
from tresor.formats import en
from tresor.sources.collect import FETCH_STATUS_FILE

# Couleurs : terminal de marché (fond bleu nuit, chiffres en police à chasse fixe), salle des
# ventes (titres à empattements ivoire, accent laiton). Vert émeraude et rouge éteint restent
# réservés au signal (demande plus forte ou plus faible) ; bleu acier et ambre pour les courbes.
PAPER = "#0B1220"  # fond de page : bleu nuit
PAPER_DARK = "#0F1828"  # encadrés (aide, étape suivante)
CARD = "#111B2E"  # panneaux
CARD_HIGH = "#16233A"  # survol, cases en relief
INK = "#EFE3C8"  # texte : crème
INK_SOFT = "#B9B2A3"  # texte secondaire
MUTED = "#7E889A"  # notes : ardoise
RULE = "#25334C"  # filets fins
RULE_SOFT = "#1B2740"  # filets entre les lignes des tableaux
PRIMARY = "#D9A441"  # accent : laiton
BRASS_SOFT = "rgba(217, 164, 65, 0.55)"
NAVY = INK  # ancien nom, gardé pour les graphiques (lignes de référence)
ALERT = "#E0675C"  # rouge éteint
RED = "#A0443C"  # rouge brique : boutons d'action, comme un jeu vidéo
UP = "#34C48B"  # vert émeraude
WARN = "#E0A646"
SERIES = ("#4F9BE8", "#E3A04F", "#A58BF0", "#3CC5A8")
GRID = "#1D2A42"
CACHE_SECONDS = 3600
REPOSITORY_URL = f"https://github.com/{GITHUB_REPOSITORY}"
SITE_URL = "https://tresor-auctions.streamlit.app"

# Deux habits pour le même site, au choix du visiteur (en haut de la barre latérale) :
# « Auction game » (pixel art, titres d'affiche, boutons de jeu vidéo) et « Finance » (sobre,
# sans personnages). Le choix vaut pour toutes les pages de la visite.
MODE_KEY = "site_mode"
GAME, FINANCE = "game", "finance"
MODES = {GAME: "Auction game", FINANCE: "Finance"}
MODE_LABELS = {
    GAME: ":material/sports_esports: Auction game",
    FINANCE: ":material/monitoring: Finance",
}
# Les deux modes, en haut de la barre latérale (noms courts : deux boutons côte à côte).
SIDEBAR_MODES = {
    GAME: (":material/gavel:", "Auctions"),
    FINANCE: (":material/monitoring:", "Finance"),
}
# Jour ou nuit, en bas de la barre latérale. Le mode jeu se joue toujours de nuit.
THEME_KEY = "site_theme"
DAY, NIGHT = "day", "night"
THEMES = {
    DAY: (":material/light_mode:", "Light"),
    NIGHT: (":material/dark_mode:", "Dark"),
}
THEME_PARAM = "theme"  # ?theme=night, comme ?mode=finance


def site_mode() -> str:
    """Le mode choisi pendant cette visite (« game » par défaut)."""
    try:
        mode = st.session_state.get(MODE_KEY, GAME)
    except Exception:  # hors de Streamlit (tests de fonctions isolées)
        mode = GAME
    return mode if mode in MODES else GAME


MODE_PARAM = "mode"  # ?mode=finance : le mode survit au rechargement et se partage par un lien


def site_theme() -> str:
    """Jour ou nuit : la nuit ne s'applique qu'au mode Finance (le jeu est toujours sombre)."""
    try:
        theme = st.session_state.get(THEME_KEY, DAY)
    except Exception:  # hors de Streamlit
        theme = DAY
    return NIGHT if theme == NIGHT and site_mode() == FINANCE else DAY


def restore_mode() -> None:
    """Au premier affichage, reprend le mode et le thème écrits dans l'adresse."""
    if MODE_KEY not in st.session_state and st.query_params.get(MODE_PARAM) == FINANCE:
        st.session_state[MODE_KEY] = FINANCE
    if THEME_KEY not in st.session_state and st.query_params.get(THEME_PARAM) == NIGHT:
        st.session_state[THEME_KEY] = NIGHT


def link_params(**extra: str) -> dict[str, str]:
    """Paramètres d'un lien interne : le mode et le thème, puis ceux de la page visée."""
    shown = {MODE_PARAM: FINANCE} if site_mode() == FINANCE else {}
    if site_theme() == NIGHT:
        shown[THEME_PARAM] = NIGHT
    return shown | extra


def _remember_mode() -> None:
    """Garde l'adresse en accord avec le mode et le thème affichés."""
    for param, value in ((MODE_PARAM, FINANCE if site_mode() == FINANCE else None),
                         (THEME_PARAM, NIGHT if site_theme() == NIGHT else None)):  # fmt: skip
        shown = st.query_params.get(param)
        if value and shown != value:
            st.query_params[param] = value
        elif value is None and shown is not None:
            del st.query_params[param]


def _choose(key: str, value: str) -> None:
    """Bouton de la barre latérale : retient le mode ou le thème choisi."""
    st.session_state[key] = value


def status_colours() -> dict[str, str]:
    """Couleurs des états des sources, dans la palette du mode affiché."""
    theme = jt if site_mode() == FINANCE else sys.modules[__name__]
    return {"vert": theme.UP, "orange": theme.WARN, "rouge": theme.ALERT}


def words(game: str, finance: str) -> str:
    """Le texte du mode en cours : celui du jeu, ou la version courte et sobre du mode Finance."""
    return finance if site_mode() == FINANCE else game


# Mode Finance : noms de pages et introductions plus courts, sans le vocabulaire du jeu.
FINANCE_PAGES = {
    "This week": "Overview",
    "Auction Arena": "Auction replay",
    "Does it work?": "Track record",
    "How it works": "Methodology",
}
# Icônes du menu, montrées sur téléphone seulement (cards.css).
NAV_ICONS = {
    "This week": ":material/calendar_month:",
    "Auction Arena": ":material/gavel:",
    "Does it work?": ":material/verified:",
    "Beat the model": ":material/sports_esports:",
    "How it works": ":material/lightbulb:",
    "Data": ":material/database:",
}
FINANCE_INTROS = {
    "Data": "CSV downloads, rebuilt every weekday evening.",
    "Auction Arena": "Replay an auction against its forecast. Totals are actual; bid timing is"
    " illustrative.",
}


# Lecture mise en cache une heure au plus (section 11 du plan). La date de modification et la
# taille du fichier font partie de la clé : un fichier réécrit est relu tout de suite.


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _read_parquet(path: str, version: tuple[int, int]) -> pd.DataFrame:
    return pd.read_parquet(path)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _read_csv(path: str, version: tuple[int, int]) -> pd.DataFrame:
    return pd.read_csv(path)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _read_json(path: str, version: tuple[int, int]) -> dict[str, object]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _version(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size


def parquet(name: str, folder: str = "output") -> pd.DataFrame:
    """Table de data/output (ou data/clean, data/raw)."""
    folders = {"output": OUTPUT_DIR, "clean": CLEAN_DIR, "raw": CLEAN_DIR.parent / "raw"}
    path = folders[folder] / name
    return _read_parquet(str(path), _version(path))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _public_csv(path: str, version: tuple[int, int]) -> bytes:
    return ad.public_table(pd.read_parquet(path)).to_csv(index=False).encode("utf-8")


def public_csv(name: str, folder: str = "output") -> bytes:
    """Fichier CSV téléchargeable d'une table, sans les colonnes à diffusion restreinte ; relu
    seulement quand le fichier change."""
    path = (OUTPUT_DIR if folder == "output" else CLEAN_DIR) / name
    return _public_csv(str(path), _version(path))


def csv(name: str) -> pd.DataFrame:
    path = OUTPUT_DIR / name
    return _read_csv(str(path), _version(path))


def correction_note(family: str | None = None) -> str:
    """Mesures ramenées vers le niveau habituel (module rules), en une phrase chacune.
    Avec `family`, seulement celles de cette famille de titres."""
    if not (OUTPUT_DIR / rules.CORRECTIONS_FILE).exists():
        return ""
    table = csv(rules.CORRECTIONS_FILE)
    table = table[table["applied"].astype(bool)]
    if family is not None:
        table = table[table["family"] == family]
    return "".join(
        f"<br><b>{escape(ad.TARGET_LABELS[row.target].capitalize())},"
        f" {escape(ad.FAMILY_LABELS[row.family].lower())}</b>: the raw models overreach, so"
        " since 21 December 2026 new forecasts are pulled toward the usual level. In tests"
        f" (2020-2026) this takes the score from {en(row.r2_raw * 100, 0, sign=True)}% to"
        f" {en(row.r2_corrected * 100, 0)}%: no better than the simple rule, but no longer worse."
        for row in table.itertuples()
    )


def json_file(name: str) -> dict[str, object]:
    """Fichier JSON de data/output, ou un dictionnaire vide s'il manque ou est illisible."""
    path = OUTPUT_DIR / name
    if not path.exists():
        return {}
    try:
        return _read_json(str(path), _version(path))
    except (OSError, ValueError):
        return {}


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _backtest_ranges(path: str, version: tuple[int, int]) -> pd.DataFrame:
    return iv.backtest_ranges(pd.read_parquet(path))


def backtest_ranges() -> pd.DataFrame:
    """Fourchette de chaque enchère du backtest (intervals.backtest_ranges), recalculée
    seulement quand le fichier du backtest change."""
    path = OUTPUT_DIR / "backtest_predictions.parquet"
    return _backtest_ranges(str(path), _version(path))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _backtest_chances(path: str, version: tuple[int, int]) -> pd.DataFrame:
    return iv.backtest_chances(pd.read_parquet(path))


def backtest_chances() -> pd.DataFrame:
    """Chance annoncée de chaque enchère du backtest (intervals.backtest_chances), en cache."""
    path = OUTPUT_DIR / "backtest_predictions.parquet"
    return _backtest_chances(str(path), _version(path))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _arena_lots(paths: tuple[str, str, str], versions: tuple) -> pd.DataFrame:
    auctions, backtest, tracking = (pd.read_parquet(path) for path in paths)
    return arena.realised_lots(auctions, backtest, tracking)


def arena_lots() -> pd.DataFrame:
    """Adjudications passées rejouables dans la salle (arena.realised_lots), recalculées
    seulement quand un des trois fichiers change."""
    paths = (
        CLEAN_DIR / "auctions.parquet",
        OUTPUT_DIR / "backtest_predictions.parquet",
        OUTPUT_DIR / live.TRACKING_FILE,
    )
    return _arena_lots(tuple(map(str, paths)), tuple(_version(path) for path in paths))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _live_ranges(paths: tuple[str, str], versions: tuple) -> pd.DataFrame:
    tracking, backtest = (pd.read_parquet(path) for path in paths)
    return ad.live_ranges(tracking, backtest)


def live_ranges() -> pd.DataFrame:
    """Résultats en direct avec leur fourchette (app_data.live_ranges), en cache."""
    paths = (OUTPUT_DIR / live.TRACKING_FILE, OUTPUT_DIR / "backtest_predictions.parquet")
    return _live_ranges(tuple(map(str, paths)), tuple(_version(path) for path in paths))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _demand_grades(path: str, version: tuple[int, int]) -> pd.DataFrame:
    return grades.grade(pd.read_parquet(path))


def demand_grades() -> pd.DataFrame:
    """Note A à F de chaque adjudication passée (module grades), en cache."""
    path = CLEAN_DIR / "auctions.parquet"
    return _demand_grades(str(path), _version(path))


def with_grades(frame: pd.DataFrame) -> pd.DataFrame:
    """Ajoute `grade` à une table d'adjudications passées (vide si la note manque)."""
    table = demand_grades().astype({"cusip": str})[["cusip", "auction_date", "grade"]]
    joined = frame.astype({"cusip": str}).merge(table, on=["cusip", "auction_date"], how="left")
    return joined.assign(grade=joined["grade"].fillna(""))


GRADE_GUIDE = (
    "<b>Demand grade</b>, A to F: how the bid-to-cover and the share of indirect bidders compare"
    " with earlier auctions of the same series. C is in line with usual, and about 1 in 7 gets an"
    " F. Two neighbouring letters are close."
)


def grade_tag(grade: str) -> str:
    """Pastille de la note de demande, avec son sens au survol."""
    if not grade:
        return "–"
    meaning = escape(grades.MEANING[grade])
    return (
        f'<span class="tr-grade tr-grade-{grade.lower()}" title="Demand grade {grade}: {meaning}"'
        f' role="img" aria-label="Demand grade {grade}: {meaning}">{grade}</span>'
    )


def range_widths() -> pd.DataFrame:
    """Largeurs des fourchettes des enchères à venir (erreurs des 3 dernières années)."""
    return iv.current_widths(parquet("backtest_predictions.parquet"), today_new_york())


def today_new_york() -> pd.Timestamp:
    return live.new_york_today(pd.Timestamp.now(tz="UTC"))


def style(figure: go.Figure, height: int = 380) -> go.Figure:
    """Mise en forme commune : nombres à l'anglaise, grille discrète ; en mode Finance, le
    papier du journal et ses couleurs (journal_theme)."""
    if site_mode() == FINANCE:
        return _journal_style(figure, height)
    figure.update_layout(
        separators=".,",  # point décimal, virgule des milliers
        template="plotly_dark",
        paper_bgcolor="rgba(0, 0, 0, 0)",  # le fond du panneau
        plot_bgcolor=CARD,
        height=height,
        # Titre en haut, légende juste au-dessus du graphique : ils ne se chevauchent pas.
        margin={"l": 10, "r": 10, "t": 90 if figure.layout.title.text else 40, "b": 10},
        title={
            "x": 0,
            "xanchor": "left",
            "y": 0.98,
            "yanchor": "top",
            "font": {"size": 18, "family": DISPLAY, "color": INK},
        },
        font={"size": 12, "family": MONO, "color": INK_SOFT},
        hoverlabel={
            "font_size": 13,
            "font_family": MONO,
            "bgcolor": CARD_HIGH,
            "bordercolor": PRIMARY,
        },
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        dragmode=False,  # au doigt, faire défiler la page ne zoome pas le graphique
    )
    figure.update_xaxes(
        gridcolor=GRID,
        zeroline=False,
        linecolor=RULE,
        fixedrange=True,
        tickfont={"family": MONO, "size": 12},
    )
    figure.update_yaxes(
        gridcolor=GRID,
        zerolinecolor=MUTED,
        linecolor=RULE,
        fixedrange=True,
        tickfont={"family": MONO, "size": 12},
    )
    return figure


def _journal_style(figure: go.Figure, height: int) -> go.Figure:
    """Le graphique tel qu'il était sur le site d'origine : fond papier, titres à empattements,
    couleurs claires (les couleurs sombres des pages sont traduites une à une)."""
    figure = go.Figure(json.loads(jt.colours(figure.to_json())))
    figure.update_layout(
        separators=".,",
        template="plotly_white",
        paper_bgcolor="rgba(0, 0, 0, 0)",
        plot_bgcolor=jt.CARD,
        height=height,
        margin={"l": 10, "r": 10, "t": 90 if figure.layout.title.text else 40, "b": 10},
        title={
            "x": 0,
            "xanchor": "left",
            "y": 0.98,
            "yanchor": "top",
            "font": {"size": 16, "family": jt.SERIF, "color": jt.INK},
        },
        font={"size": 13, "family": jt.SANS, "color": jt.INK_SOFT},
        hoverlabel={"font_size": 13, "font_family": jt.SANS},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        dragmode=False,  # au doigt, faire défiler la page ne zoome pas le graphique
    )
    figure.update_xaxes(gridcolor=jt.GRID, zeroline=False, linecolor=jt.RULE,
                        title_font_size=12,
                        tickfont={"family": jt.SANS, "size": 12}, fixedrange=True)  # fmt: skip
    figure.update_yaxes(gridcolor=jt.GRID, zerolinecolor=jt.MUTED, linecolor=jt.RULE,
                        title_font_size=12,
                        tickfont={"family": jt.SANS, "size": 12}, fixedrange=True)  # fmt: skip
    if site_theme() == NIGHT:  # mêmes graphiques, couleurs de nuit
        figure.update_layout(template="plotly_dark")
        figure = go.Figure(json.loads(jt.night(figure.to_json())))
    return figure


# Style du tableau de bord, en CSS : mis dans .streamlit/config.toml (polices, coins), ces
# réglages empêchaient l'application de démarrer sur Streamlit Community Cloud. Les icônes
# gardent leur propre police.
FONT = (
    "https://fonts.googleapis.com/css2?family=Anton&family=Silkscreen:wght@400;700"
    "&family=Inter:wght@400;500;600;700"
    "&family=JetBrains+Mono:wght@400;500;700&display=swap"
)
# Titres en capitales étroites (affiche de jeu), texte et chiffres en chasse fixe (terminal),
# petites étiquettes en police pixel.
DISPLAY = "'Anton', Impact, 'Arial Narrow', sans-serif"
MONO = "'JetBrains Mono', ui-monospace, Menlo, monospace"
PIXEL = "'Silkscreen', ui-monospace, monospace"
SERIF = DISPLAY  # ancien nom
SANS = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"  # mode Finance
STEPS = (
    "polygon(0 4px, 4px 4px, 4px 0, calc(100% - 4px) 0, calc(100% - 4px) 4px, 100% 4px,"
    " 100% calc(100% - 4px), calc(100% - 4px) calc(100% - 4px), calc(100% - 4px) 100%,"
    " 4px 100%, 4px calc(100% - 4px), 0 calc(100% - 4px))"
)  # coins en escalier, comme un bouton de jeu en pixels
PAGE_CSS = f"""
<style>
@import url('{FONT}');
p, li, label, td, th, input, textarea, summary, small, .stCaption,
[data-testid="stMarkdownContainer"], button p,
[data-testid="stNavSectionHeader"] {{ font-family: {MONO} !important; }}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {{
  font-size: 0.9rem; }}
/* Fond : un quadrillage très discret, comme du papier millimétré dans le noir. */
.stApp {{ background-color: {PAPER};
  background-image: linear-gradient(rgba(239, 227, 200, 0.022) 1px, transparent 1px),
    linear-gradient(90deg, rgba(239, 227, 200, 0.022) 1px, transparent 1px);
  background-size: 28px 28px; }}
/* Titres : capitales étroites, comme une affiche. */
h1, h2, h3, h4, .tr-panel-head, .tr-step-title {{ font-family: {DISPLAY} !important;
  color: {INK}; font-weight: 400 !important; letter-spacing: 0.01em; }}
h1 {{ font-size: 3.2rem !important; line-height: 1 !important; text-transform: uppercase;
  padding: 0.3rem 0 0.5rem 0 !important; }}
h2 {{ font-size: 1.45rem !important; border-top: 1px solid {RULE}; padding-top: 0.6rem !important;
  margin-top: 0.8rem; }}
h3 {{ font-size: 1.2rem !important; }}
a {{ color: {PRIMARY}; }}
.block-container {{ padding-top: 2.4rem; padding-left: 2rem; padding-right: 2rem;
  max-width: none; }}
/* L'en-tête de Streamlit ne garde que son menu, sans fond : l'en-tête du site est en dessous. */
[data-testid="stHeader"] {{ background: transparent; height: 2.2rem; }}
/* En-tête du site, façon titre de journal : nom, date de mise à jour, filet double, rubriques. */
.st-key-topbar {{ background: transparent; border-bottom: 1px solid {PRIMARY}; border-radius: 0;
  padding: 0.2rem 0 0 0; margin-bottom: 1.2rem; gap: 0.4rem; }}
.st-key-topnav {{ border-top: 1px solid {RULE}; padding-top: 0.1rem; flex-wrap: wrap;
  gap: 0.1rem 0.6rem !important; }}
.st-key-topnav [data-testid="stPageLink"] a {{ padding: 0.35rem 0.4rem; border-radius: 0;
  border-bottom: 2px solid transparent; background: transparent !important; }}
.st-key-topnav [data-testid="stPageLink"] a p,
.st-key-topnav [data-testid="stPageLink"] a span {{ color: {INK_SOFT} !important;
  font-family: {MONO} !important; font-size: 0.78rem; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.08em; }}
.st-key-topnav [data-testid="stPageLink"] a:hover p {{ color: {INK} !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a {{ border-bottom-color: {PRIMARY}; }}
.st-key-topnav [class*="st-key-nav_on_"] a p {{ color: {INK} !important; }}
.st-key-topnav [class*="st-key-nav_"],
.st-key-topnav > [data-testid="stLayoutWrapper"] {{ width: auto !important;
  flex: 0 0 auto !important; min-width: 0 !important; }}
.st-key-topbar button {{ background: {CARD_HIGH} !important; }}
.st-key-topbar button p, .st-key-topbar button span {{ color: {INK} !important; }}
.st-key-topbar button:hover {{ background: {PRIMARY}; }}
.st-key-topbar button:hover p, .st-key-topbar button:hover span {{ color: {PAPER} !important; }}
.tr-topline {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 1rem;
  padding-bottom: 0.45rem; }}
.tr-topline .tr-logo {{ margin-right: -0.4rem; flex-shrink: 0; align-self: center; }}
.tr-topline .tr-brand {{ color: {INK}; font-family: {DISPLAY}; font-weight: 400;
  font-size: 2.1rem; letter-spacing: 0.01em; line-height: 1.1; text-transform: uppercase; }}
.tr-topline .tr-cast {{ color: {PRIMARY}; }}
.tr-topline .tr-tagline {{ color: {INK_SOFT}; font-family: {MONO}; font-size: 0.85rem; }}
.tr-logo, .tr-sprite {{ image-rendering: pixelated; }}
.tr-topline .tr-meta {{ color: {MUTED}; font-size: 0.8rem; text-transform: uppercase;
  letter-spacing: 0.06em; }}
.tr-topline .tr-alert {{ color: {WARN}; font-size: 0.85rem; text-decoration: none; }}
.tr-topline .tr-alert:hover {{ text-decoration: underline; }}
/* Bandeau animé des enchères à venir : défile seul, s'arrête au survol. */
.tr-ticker {{ overflow: hidden; background: {CARD}; border-top: 1px solid {RULE};
  border-bottom: 1px solid {RULE}; margin-bottom: 0.9rem; white-space: nowrap; }}
.tr-track {{ display: inline-flex; animation: tr-scroll var(--tr-duration, 60s) linear infinite; }}
.tr-ticker:hover .tr-track {{ animation-play-state: paused; }}
.tr-tick {{ display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.55rem 1.1rem;
  font-family: {MONO};
  border-right: 1px solid {RULE}; font-size: 0.85rem; color: {INK_SOFT};
  font-variant-numeric: tabular-nums; }}
.tr-tick b {{ color: {INK}; }}
@keyframes tr-scroll {{ from {{ transform: translateX(0); }}
  to {{ transform: translateX(-50%); }} }}
/* Carte « Next auction » : la une. Filet épais en haut, date en grand, à empattements. Seule la
   position bouge à l'arrivée, jamais l'opacité : en pause, la carte reste visible. */
.tr-hero {{ background: {CARD}; color: {INK}; border: 1px solid {RULE};
  border-top: 2px solid {PRIMARY}; box-shadow: 0 18px 40px -24px rgba(0, 0, 0, 0.8);
  border-radius: 0; padding: 1rem 1.2rem 1.1rem 1.2rem;
  margin-bottom: 0.9rem; animation: tr-rise 0.6s ease-out; }}
.tr-hero .tr-kicker {{ color: {PRIMARY}; font-family: {PIXEL}; font-size: 0.78rem;
  letter-spacing: 0.04em; text-transform: uppercase; }}
.tr-hero .tr-when {{ font-family: {DISPLAY}; font-size: 2.7rem; font-weight: 400;
  letter-spacing: 0.01em; margin: 0.15rem 0 0 0; line-height: 1.05; text-transform: uppercase; }}
.tr-hero .tr-what {{ color: {INK_SOFT}; font-family: {MONO}; font-size: 0.92rem;
  margin: 0.3rem 0 0.7rem 0; }}
/* Personnage en pixels dans le coin d'une carte (accueil, jeu). */
.tr-hero {{ position: relative; }}
.tr-hero .tr-sprite {{ position: absolute; right: 1rem; top: 0.9rem; }}
.tr-hero.tr-with-sprite .tr-when, .tr-hero.tr-with-sprite .tr-what,
.tr-hero.tr-with-sprite .tr-kicker {{ padding-right: 6.5rem; }}
.tr-hero .tr-tag {{ font-size: 0.95rem; padding: 0.25rem 0.6rem; }}
.tr-hero .tr-line {{ color: {INK}; font-size: 0.92rem; margin-top: 0.7rem; line-height: 1.55; }}
.tr-hero .tr-foot {{ color: {MUTED}; font-size: 0.8rem; margin-top: 0.7rem; line-height: 1.45;
  border-top: 1px solid {RULE}; padding-top: 0.6rem; }}
.st-key-panel_gaps {{ animation: tr-rise 0.6s ease-out; }}
@keyframes tr-rise {{ from {{ transform: translateY(10px); }} to {{ transform: none; }} }}
@media (prefers-reduced-motion: reduce) {{
  .tr-track, .tr-hero, .st-key-panel_gaps {{ animation: none; }}
}}
.tr-intro {{ color: {INK_SOFT}; font-family: {MONO}; font-size: 0.95rem; line-height: 1.65;
  margin: 0 0 1rem 0; }}
/* « How it works » : les cinq étapes, numérotées comme les chapitres d'un article. */
.tr-steps {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
  gap: 0 1.2rem; margin: 0.2rem 0 1.2rem 0; }}
.tr-step {{ padding: 0.6rem 0 0.4rem 0; }}
.tr-step-n {{ display: inline-block; font-family: {DISPLAY}; font-size: 1.9rem; color: {PRIMARY};
  line-height: 1; border: 2px solid {PRIMARY}; padding: 0.3rem 0.45rem 0.25rem; }}
.tr-step-title {{ font-size: 1.35rem; margin: 0.55rem 0 0.2rem 0; }}
.tr-step-text {{ color: {INK_SOFT}; font-size: 0.86rem; line-height: 1.5; }}
/* Fin de page : l'étape suivante du parcours. */
[class*="st-key-next_"] {{ background: {PAPER_DARK}; border-left: 3px solid {PRIMARY};
  border-radius: 0; padding: 0.8rem 1rem; margin: 1rem 0 1rem 0; }}
.tr-next-text {{ color: {INK}; font-family: {MONO}; font-size: 0.95rem; font-weight: 700; }}
[class*="st-key-next_"] [data-testid="stPageLink"] a p {{ color: {PRIMARY} !important;
  font-weight: 600; }}
/* Accueil : ce que fait le site, en une phrase (le chapeau), et la légende du signal. */
.tr-welcome {{ display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1.6rem;
  margin: 0 0 1rem 0; }}
.tr-welcome-text {{ flex: 1 1 32rem; color: {INK}; font-family: {MONO}; font-size: 0.98rem;
  line-height: 1.65; }}
.tr-legend {{ display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; color: {INK_SOFT};
  font-size: 0.82rem; }}
.tr-legend span {{ display: inline-flex; align-items: center; gap: 0.35rem; }}
/* Carte « Is the signal reliable? » sous la prochaine enchère. */
.tr-trust {{ padding: 0 0.9rem 0.2rem 0.9rem; }}
.tr-trust-row {{ display: flex; gap: 0.8rem; align-items: baseline; padding: 0.4rem 0;
  font-size: 0.86rem; color: {INK_SOFT}; line-height: 1.45; }}
.tr-trust-row + .tr-trust-row {{ border-top: 1px solid {RULE}; }}
.tr-trust-value {{ font-family: {MONO}; font-size: 1.5rem; font-weight: 500; color: {PRIMARY};
  min-width: 3.8rem; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.tr-panel {{ background: {CARD}; border: 1px solid {RULE}; border-top: 2px solid {BRASS_SOFT};
  border-radius: 0; margin-bottom: 1rem; overflow-x: auto; }}
.tr-panel-head {{ font-size: 1.35rem; padding: 0.65rem 0.9rem 0.45rem 0.9rem; }}
.tr-panel-note {{ color: {MUTED}; font-size: 0.8rem; padding: 0.5rem 0.9rem 0.7rem 0.9rem; }}
details.tr-help > summary {{ list-style: none; cursor: pointer; display: flex;
  justify-content: space-between; align-items: baseline; gap: 0.6rem; }}
details.tr-help > summary::-webkit-details-marker {{ display: none; }}
.tr-how {{ color: {PRIMARY}; font-family: {PIXEL}; font-size: 0.72rem;
  font-weight: 400; white-space: nowrap; text-transform: uppercase; letter-spacing: 0.06em; }}
.tr-how::before {{ content: "ⓘ "; }}
details.tr-help[open] .tr-how {{ color: {MUTED}; }}
.tr-help-body {{ margin: 0 0.9rem 0.7rem 0.9rem; padding: 0.55rem 0.8rem 0.55rem 1.7rem;
  background: {PAPER_DARK}; border-left: 3px solid {PRIMARY}; color: {INK};
  font-size: 0.82rem; line-height: 1.45; }}
.tr-help-body li {{ margin: 0.15rem 0; font-size: 0.82rem !important; line-height: 1.45; }}
[class*="st-key-panel"] .tr-panel-head {{ padding: 0 0 0.3rem 0; }}
[class*="st-key-panel"] .tr-help-body {{ margin: 0.2rem 0 0.4rem 0; }}
.tr-reading {{ font-size: 0.92rem; color: {INK}; line-height: 1.55; margin-bottom: 0.5rem; }}
.tr-reading .tr-tag {{ margin-right: 0.35rem; }}
.tr-small {{ color: {MUTED}; font-size: 0.8rem; line-height: 1.45; }}
.tr-range {{ color: {MUTED}; font-size: 0.75rem; white-space: nowrap; }}
.tr-body {{ padding: 0 0.9rem 0.7rem 0.9rem; color: {INK}; }}
.tr-body p, .tr-body li {{ font-size: 0.92rem !important; line-height: 1.6; }}
.tr-body p {{ margin: 0 0 0.3rem 0; }}
.tr-body ul {{ margin: 0; padding-left: 1.2rem; }}
/* Tableaux : sans fond, filet noir sous l'en-tête, filets fins entre les lignes. */
table.tr-table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem;
  font-variant-numeric: tabular-nums; }}
table.tr-table th {{ background: {CARD}; color: {INK}; font-family: {PIXEL} !important;
  font-weight: 400; font-size: 0.7rem;
  text-transform: uppercase; letter-spacing: 0.06em; padding: 0.5rem 0.55rem;
  border-bottom: 1px solid {BRASS_SOFT}; white-space: nowrap; }}
table.tr-table td.tr-right {{ font-family: {MONO}; font-size: 0.84rem; }}
table.tr-table td {{ padding: 0.45rem 0.55rem; border-bottom: 1px solid {RULE_SOFT};
  white-space: nowrap; }}
table.tr-table tbody tr:hover td {{ background: {CARD_HIGH}; }}
table.tr-table td.tr-wrap {{ white-space: normal; }}
.tr-scroll {{ max-height: 30rem; overflow-y: auto; }}
.tr-scroll table.tr-table th {{ position: sticky; top: 0; z-index: 1; }}
table.tr-table tr:last-child td {{ border-bottom: none; }}
.tr-right {{ text-align: right; }}
.tr-up {{ color: {UP}; }}
.tr-down {{ color: {ALERT}; }}
.tr-flat {{ color: {MUTED}; }}
.tr-tag {{ display: inline-block; padding: 0.15rem 0.5rem 0.1rem; border-radius: 0;
  font-family: {PIXEL}; font-size: 0.72rem; font-weight: 400; text-transform: uppercase;
  letter-spacing: 0.02em; clip-path: {STEPS}; }}
.tr-weak {{ background: rgba(224, 103, 92, 0.16); color: #F2A39B; }}
.tr-strong {{ background: rgba(52, 196, 139, 0.15); color: #7FE0B6; }}
.tr-normal {{ background: {CARD_HIGH}; color: {INK_SOFT}; }}
.tr-grid {{ display: grid; grid-template-columns: 1.3fr 1fr 1fr; gap: 4px;
  padding: 0 0.9rem 0.2rem 0.9rem; font-size: 0.82rem; font-variant-numeric: tabular-nums; }}
.tr-grid .tr-cell {{ padding: 0.55rem 0.2rem; text-align: center; border-radius: 0; }}
.tr-grid .tr-label {{ padding: 0.55rem 0.2rem; color: {INK}; font-weight: 500; }}
.tr-grid .tr-colhead {{ text-align: center; color: {INK}; font-weight: 600; font-size: 0.72rem;
  text-transform: uppercase; letter-spacing: 0.06em; padding: 0.2rem 0; }}
.tr-better {{ background: rgba(52, 196, 139, 0.15); color: #7FE0B6; }}
.tr-better-text {{ color: {UP}; }}
.tr-worse-text {{ color: {ALERT}; }}
.tr-unclear-text {{ color: {INK_SOFT}; }}
.tr-worse {{ background: rgba(224, 103, 92, 0.16); color: #F2A39B; }}
.tr-unclear {{ background: {CARD_HIGH}; color: {INK_SOFT}; }}
/* Chiffres clés : grands, à empattements, séparés par des filets verticaux. */
.tr-stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); }}
.tr-stats.tr-three {{ grid-template-columns: repeat(3, 1fr); }}
.tr-stats.tr-three .tr-stat {{ padding-right: 0.3rem; }}
.tr-stat {{ padding: 0.3rem 0.9rem 0.8rem 0.9rem; }}
.tr-stat + .tr-stat {{ border-left: 1px solid {RULE}; }}
.tr-stat .tr-value {{ font-family: {MONO}; font-size: 1.75rem; font-weight: 500;
  letter-spacing: -0.01em; color: {INK}; font-variant-numeric: tabular-nums; }}
.tr-stat .tr-text {{ color: {INK_SOFT}; font-size: 0.82rem; line-height: 1.4; }}
.tr-dot {{ display: inline-block; width: 0.5rem; height: 0.5rem; border-radius: 50%;
  margin-right: 0.45rem; }}
[class*="st-key-panel"] {{ background: {CARD}; border: 1px solid {RULE} !important;
  border-top: 2px solid {BRASS_SOFT} !important; border-radius: 0; }}
/* Jeu : le verdict tamponné, le score final, et deux réponses de couleurs différentes. */
.tr-verdict {{ display: inline-block; font-family: {DISPLAY}; font-size: 3.4rem; line-height: 1;
  text-transform: uppercase; padding: 0.35rem 0.9rem; border: 4px solid currentColor;
  transform: rotate(-2deg); margin: 0.2rem 0 0.9rem 0; }}
@media (prefers-reduced-motion: no-preference) {{
  .tr-verdict {{ animation: tr-stamp 0.28s steps(4) both; }} }}
@keyframes tr-stamp {{ from {{ transform: rotate(-2deg) scale(1.7); opacity: 0; }}
  to {{ transform: rotate(-2deg) scale(1); opacity: 1; }} }}
.tr-score {{ font-family: {DISPLAY}; font-size: 4.6rem; line-height: 1; color: {INK};
  margin: 0.5rem 0 0.2rem 0; }}
.tr-question {{ font-family: {DISPLAY}; font-size: 1.7rem; line-height: 1.2; color: {INK};
  margin: 0.2rem 0 0.6rem 0; }}
.st-key-call_up [data-testid="stBaseButton-primary"] {{ background: #1E7552 !important;
  box-shadow: inset 0 -4px 0 #125039, inset 0 0 0 2px #3FA97F; }}
.st-key-call_down [data-testid="stBaseButton-primary"] {{ background: #A2463E !important; }}
[class*="st-key-call_"] button {{ min-height: 56px; }}
[class*="st-key-call_"] button p {{ font-size: 1.05rem !important; }}
[data-testid="stProgress"] [role="progressbar"] *, [data-variant="segmented_control"],
[data-variant="pills"] {{ border-radius: 0 !important; }}
/* Boutons d'action : rouge brique, coins en escalier, ombre portée en dessous : des boutons
   de jeu vidéo en pixels. Les autres boutons gardent la même forme, en bleu nuit. */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-secondary"] {{
  border: 0 !important; border-radius: 0 !important; clip-path: {STEPS};
  box-shadow: inset 0 -4px 0 rgba(0, 0, 0, 0.3); }}
[data-testid="stBaseButton-primary"] {{ background: {RED} !important;
  box-shadow: inset 0 -4px 0 #7A3530, inset 0 0 0 2px #C9685E; }}
[data-testid="stBaseButton-secondary"] {{ background: {CARD_HIGH} !important; }}
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primary"] span,
[data-testid="stBaseButton-secondary"] p {{ color: {INK} !important; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.04em; font-size: 0.82rem; }}
[data-testid="stBaseButton-primary"]:hover {{ background: #C4625A !important; }}
[data-testid="stBaseButton-secondary"]:hover {{ background: #1F2D4A !important; }}
[data-testid="stBaseButton-primary"]:active, [data-testid="stBaseButton-secondary"]:active {{
  transform: translateY(2px); box-shadow: none; }}
.tr-mono {{ font-family: {MONO}; }}
/* Salle des ventes : le cadre prend toute la largeur, sa hauteur suit son contenu. */
.st-key-arena iframe {{ width: 100%; border: 0; display: block; }}
/* Composants de Streamlit dans le même esprit : coins droits, filets fins. */
[data-testid="stExpander"] details {{ border-radius: 0; border-color: {RULE};
  background: {CARD}; }}
[data-testid="stExpander"] summary p {{ font-family: {DISPLAY} !important; font-size: 1.15rem;
  font-weight: 400; color: {INK}; letter-spacing: 0.01em; }}
[data-testid="stPopover"] button, [data-testid="stBaseButton-secondary"] {{ border-radius: 2px; }}
@media (max-width: 1240px) {{
  .st-key-home_grid [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-home_grid [data-testid="stColumn"] {{ flex: 1 1 100% !important; min-width: 100%; }}
}}
@media (max-width: 640px) {{
  table.tr-table td, table.tr-table th {{ padding: 0.4rem 0.5rem; }}
  /* Téléphone : un en-tête court, onglets sur une ligne que l'on fait défiler au doigt. */
  .tr-topline .tr-tagline {{ display: none; }}
  .tr-topline .tr-brand {{ font-size: 1.7rem; }}
  h1 {{ font-size: 2.3rem !important; }}
  .tr-hero .tr-sprite {{ width: 56px; height: auto; }}
  .tr-hero.tr-with-sprite .tr-when, .tr-hero.tr-with-sprite .tr-what,
  .tr-hero.tr-with-sprite .tr-kicker {{ padding-right: 4rem; }}
  .tr-topline .tr-meta {{ font-size: 0.7rem; }}
  .st-key-topbar [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: 0.5rem; }}
  [data-testid="stButtonGroup"] [role="radiogroup"] {{ flex-wrap: wrap; row-gap: 0.3rem; }}
  .st-key-topbar [data-testid="stColumn"] {{ min-width: 0 !important; }}
  .st-key-topbar [data-testid="stColumn"]:last-child {{ flex: 0 0 auto !important;
    width: auto !important; }}
  .st-key-topbar [data-testid="stColumn"]:last-child button p {{ display: none; }}
  .st-key-topbar .st-key-topnav.st-key-topnav {{ flex-wrap: wrap !important;
    row-gap: 0 !important; }}
  .tr-welcome-text {{ font-size: 1rem; }}
  .tr-hero .tr-when {{ font-size: 2rem; }}
  .tr-stat + .tr-stat {{ border-left: none; }}
  /* Carte du jeu : les chiffres deux par deux, pour garder les boutons à portée de pouce. */
  .tr-hero .tr-stats {{ grid-template-columns: repeat(2, 1fr); }}
  .tr-hero .tr-stat {{ padding: 0.3rem 0.4rem 0.6rem 0; }}
  .tr-hero .tr-stat .tr-value {{ font-size: 1.5rem; }}
}}
/* Sélecteur de style, tout en haut à gauche : un halo qui pulse donne envie de cliquer. */
.st-key-stylebar {{ margin: 0 0 1rem 0; }}
.st-key-stylebar [role="radiogroup"] {{ border-radius: 4px;
  animation: tr-pulse 2.4s ease-in-out infinite; }}
.st-key-stylebar [data-variant="segmented_control"] {{ padding: 0.7rem 1.4rem !important;
  transition: transform .15s ease, background .2s ease; }}
.st-key-stylebar [data-variant="segmented_control"]:hover {{ transform: translateY(-2px); }}
.st-key-stylebar [data-variant="segmented_control"] p {{ font-weight: 700; font-size: 1.05rem; }}
.st-key-stylebar [data-variant="segmented_control"][aria-checked="true"] {{
  background: {PRIMARY} !important; border-color: {PRIMARY} !important; }}
.st-key-stylebar [data-variant="segmented_control"][aria-checked="true"] * {{
  color: {PAPER} !important; }}
.st-key-stylebar:hover [role="radiogroup"] {{ animation: none; }}
.tr-switch-hint {{ color: {INK_SOFT}; font-size: 0.95rem; font-weight: 600; white-space: nowrap;
  margin-left: 0.4rem; }}
.tr-switch-hint .tr-arrow {{ display: inline-block; color: {PRIMARY};
  animation: tr-nudge 1.3s ease-in-out infinite; }}
@keyframes tr-pulse {{ 0%, 100% {{ box-shadow: 0 0 0 0 rgba(217, 164, 65, .55); }}
  60% {{ box-shadow: 0 0 0 8px rgba(217, 164, 65, 0); }} }}
@keyframes tr-nudge {{ 0%, 100% {{ transform: translateX(0); }}
  50% {{ transform: translateX(-5px); }} }}
@media (prefers-reduced-motion: reduce) {{
  .st-key-stylebar [role="radiogroup"], .tr-switch-hint .tr-arrow {{ animation: none; }} }}
@media (max-width: 640px) {{
  .tr-switch-hint {{ display: none; }}
  .st-key-stylebar [role="radiogroup"] {{ flex-wrap: nowrap !important; }}
  .st-key-stylebar [data-variant="segmented_control"] {{ padding: 0.55rem 0.8rem !important; }}
  .st-key-stylebar [data-variant="segmented_control"] p {{ font-size: 0.92rem !important; }}
}}
/* « 7 in 10 » : dix panneaux (ou dix points), les probables levés. */
.tr-chance {{ margin-top: 0.9rem; }}
.tr-marks {{ display: flex; flex-wrap: nowrap; gap: 4px; align-items: flex-end; height: 40px; }}
.tr-marks span {{ line-height: 0; flex: 0 1 34px; }}
.tr-marks svg {{ width: 100%; height: auto; }}
.tr-up-paddle {{ transform: translateY(-8px); }}
.tr-down-paddle {{ opacity: 0.22; }}
.tr-marks .tr-pip {{ flex: 0 0 16px; height: 16px; border-radius: 50%; background: {RULE}; }}
.tr-chance-weak .tr-pip-on {{ background: {ALERT}; }}
.tr-chance-strong .tr-pip-on {{ background: {UP}; }}
.tr-chance-even .tr-pip-on {{ background: {MUTED}; }}
.tr-chance-text {{ font-size: 1.02rem; font-weight: 600; color: {INK}; margin-top: 0.35rem; }}
.tr-sub {{ font-weight: 600; font-size: 1.05rem; color: {INK}; margin: 0.4rem 0 0.2rem 0; }}
/* « How it works » : cinq scènes sur le même axe, qui se posent quand on défile. */
.tr-story {{ margin: 0.4rem 0 1.6rem 0; }}
.tr-scene {{ display: grid; grid-template-columns: minmax(14rem, 1fr) 2fr; gap: 1rem 2.5rem;
  align-items: center; padding: 1.4rem 0; border-top: 1px solid {RULE}; }}
.tr-scene-text {{ color: {INK_SOFT}; font-size: 1.02rem; line-height: 1.5; max-width: 26rem; }}
.tr-scene-svg {{ width: 100%; max-height: 280px; }}
.tr-scene-svg .st-axis {{ stroke: {MUTED}; stroke-width: 1; }}
.tr-scene-svg .st-tick, .tr-scene-svg .st-small {{ fill: {INK_SOFT}; font-size: 12px; }}
.tr-scene-svg .st-label {{ fill: {INK}; font-size: 14px; font-weight: 600; }}
.tr-scene-svg .st-question {{ fill: {PRIMARY}; font-size: 72px; font-weight: 700; }}
.tr-scene-svg .st-past {{ fill: {MUTED}; }}
.tr-scene-svg .st-usual {{ stroke: {INK}; stroke-width: 2; stroke-dasharray: 6 4; }}
.tr-scene-svg .st-vote {{ fill: {SERIES[0]}; }}
.tr-scene-svg .st-band {{ fill: {SERIES[0]}; opacity: 0.28; }}
.tr-scene-svg .st-forecast {{ fill: {SERIES[0]}; }}
.tr-scene-svg .st-result {{ stroke: {PRIMARY}; stroke-width: 2; }}
.tr-scene-svg .st-hit {{ fill: {PRIMARY}; }}
.tr-scene-svg .st-back {{ opacity: 0.4; }}
@supports (animation-timeline: view()) {{
  @media (prefers-reduced-motion: no-preference) {{
    .tr-scene {{ animation: tr-settle linear both; animation-timeline: view();
      animation-range: entry 0% entry 90%; }} }} }}
@keyframes tr-settle {{ from {{ opacity: 0.25; transform: translateY(40px); }}
  to {{ opacity: 1; transform: none; }} }}
@media (max-width: 640px) {{
  .tr-scene {{ grid-template-columns: 1fr; padding: 1rem 0; }}
  .tr-scene-svg .st-tick, .tr-scene-svg .st-small {{ font-size: 18px; }}
  .tr-scene-svg .st-label {{ font-size: 20px; }}
}}
</style>
"""


# Mode « Finance » : l'habit d'origine du site, façon journal financier, en clair
# (journal_theme), à la place du style « Auction game ».
FINANCE_CSS = (
    jt.JOURNAL_CSS + jt.WIDGETS_CSS + cards.css(jt, jt.CARD) + jt.FINISH_CSS + jt.POLY_CSS
    + sidebar.css(jt, jt.SIDE, jt.SERIF, jt.SANS, "10px")
)  # fmt: skip
FINANCE_NIGHT_CSS = jt.night(FINANCE_CSS)  # le même style, couleurs de nuit
PAGE_CSS += cards.css(sys.modules[__name__], PAPER)
PAGE_CSS += sidebar.css(sys.modules[__name__], PAPER_DARK, DISPLAY, MONO, "4px")


def page_style() -> None:
    """Style du tableau de bord pour toutes les pages, et celui du mode Finance s'il est choisi
    (de jour ou de nuit)."""
    if site_mode() == GAME:
        css = PAGE_CSS
    else:
        css = FINANCE_NIGHT_CSS if site_theme() == NIGHT else FINANCE_CSS
    st.markdown(css, unsafe_allow_html=True)


# Logo de CoverCast, le même dans les deux modes : deux barres (les dernières enchères) et une
# barre en pointillés (la prochaine, prévue). En jeu, laiton sur bleu nuit ; en Finance, encre.
LOGO = sidebar.mark(PRIMARY, PAPER)
LOGO_FINANCE = sidebar.mark(jt.INK, jt.PAPER)
BRAND = '<span class="tr-brand">Cover<span class="tr-cast">Cast</span></span>'


def logo() -> str:
    """Logo du mode affiché (la nuit passe par le CSS : les couleurs y sont traduites)."""
    mark = LOGO_FINANCE if site_mode() == FINANCE else LOGO
    return jt.night(mark) if site_theme() == NIGHT else mark


def stale_since(run_at: object, today: pd.Timestamp) -> str:
    """Jour de la dernière mise à jour si elle a plus de deux jours ouvrés (le passage du soir
    arrive parfois dans la nuit) ; vide si elle est récente ou illisible."""
    try:
        day = pd.Timestamp(str(run_at)).tz_convert(NEW_YORK_TZ)
    except (ValueError, TypeError):
        return ""
    if pd.isna(day) or np.busday_count(day.date(), pd.Timestamp(today).date()) <= 2:
        return ""
    return date_en(day, year=False)


def run_page(page: object) -> None:
    """Affiche la page ; un fichier de données absent ou illisible donne un message clair, et le
    détail va dans le journal du serveur."""
    try:
        page.run()  # type: ignore[attr-defined]
    except OSError:
        logging.getLogger(__name__).exception("page illisible")
        st.error("This page cannot read its data right now. Please try again in a few minutes.")


FRED_TERMS = "https://fred.stlouisfed.org/docs/api/terms_of_use.html"


def footer() -> None:
    """Bas de chaque page : ce que le site n'est pas, et la mention demandée par FRED."""
    st.markdown(
        f'<footer class="tr-footer"><p>{exports.DISCLAIMER} Not affiliated with the US'
        " Treasury.</p><p>This product uses the FRED® API but is not endorsed or certified by"
        " the Federal Reserve Bank of St. Louis. By using this site you agree to the"
        f' <a href="{FRED_TERMS}" target="_blank" rel="noopener">FRED® API Terms of Use</a>.</p>'
        f'<p><a href="{REPOSITORY_URL}" target="_blank" rel="noopener">Source code</a></p>'
        "</footer>",
        unsafe_allow_html=True,
    )


def side_bar(pages: list, current: object | None = None) -> None:
    """Barre latérale, sur chaque page : logo, choix du mode, pages du site, puis jour ou nuit
    tout en bas. Le jeu n'a pas sa place dans le mode Finance : sa page n'y est pas listée."""
    with st.sidebar:
        st.markdown(sidebar.brand_html(logo()), unsafe_allow_html=True)
        with st.container(key="sb_modes", horizontal=True, gap=None):
            for mode, (icon, text) in SIDEBAR_MODES.items():
                st.button(
                    text, icon=icon, key=f"sb_mode_{mode}", width="stretch",
                    type="primary" if site_mode() == mode else "secondary",
                    on_click=_choose, args=(MODE_KEY, mode),
                )  # fmt: skip
        for item in pages:
            if site_mode() == FINANCE and item.title == "Beat the model":
                continue
            active = current is not None and item.url_path == current.url_path
            # Page ouverte : sur fond gris, dans un conteneur nommé que le CSS reconnaît.
            with st.container(key=f"sb_{'on' if active else 'off'}_{item.url_path or 'home'}"):
                label = item.title
                if site_mode() == FINANCE:
                    label = FINANCE_PAGES.get(label, label)
                st.page_link(
                    item, label=label, icon=NAV_ICONS.get(item.title), query_params=link_params()
                )
        with st.container(key="sb_foot"):
            if site_mode() == FINANCE:
                with st.container(key="sb_theme", horizontal=True, gap=None):
                    for theme, (icon, text) in THEMES.items():
                        st.button(
                            text, icon=icon, key=f"sb_theme_{theme}", width="stretch",
                            type="primary" if site_theme() == theme else "secondary",
                            on_click=_choose, args=(THEME_KEY, theme),
                        )  # fmt: skip
            else:
                st.markdown(
                    '<p class="tr-sb-note">The game is played at night.'
                    " Light and dark are in Finance mode.</p>",
                    unsafe_allow_html=True,
                )
    _remember_mode()


def top_bar(pages: list | None = None, current: object | None = None) -> None:
    """En-tête du site, sur chaque page : la barre latérale, puis nom et logo (sur téléphone),
    heure de la dernière mise à jour, alerte éventuelle sur les sources, bouton de mise à
    jour."""
    status = json_file(live.STATUS_FILE)
    quality = json_file("data_quality.json")
    fetch = json_file(FETCH_STATUS_FILE)
    problems = []
    if fetch and ad.failed_sources(fetch):
        problems.append(f"{len(ad.failed_sources(fetch))} source(s) failed to update")
    if quality and quality.get("status") == "rouge":
        problems.append("data check failed")
    if late := stale_since(status.get("run_at"), today_new_york()):
        problems.append(f"no update since {late}")
    alert = (
        f'<a class="tr-alert" href="donnees{words("", "?mode=finance")}" target="_self">'
        f"⚠ {escape('; '.join(problems))}</a>"
        if problems
        else ""
    )
    tagline = words(
        "Demand forecasts for US Treasury auctions", "US Treasury auction demand forecasts"
    )
    side_bar(pages or [], current)
    updated = re.sub(r", \d{4}", "", moment_en(status.get("run_at")))  # sans l'année
    with st.container(key="topbar"):
        left, right = st.columns([6, 1], vertical_alignment="center")
        left.markdown(
            f'<div class="tr-topline">{logo()}{BRAND}'
            f'<span class="tr-tagline">{tagline}</span>'
            f'<span class="tr-meta">Data updated {escape(updated)}</span>'
            f"{alert}</div>",
            unsafe_allow_html=True,
        )
        clicked = right.button(
            "Refresh now",
            icon=":material/refresh:",
            width="stretch",
            help="Reloads the auction calendar and today's yields, then recomputes provisional"
            " forecasts with the existing models. Official forecasts are recorded each evening.",
        )
    if clicked:  # les messages s'affichent sous le bandeau, pas dedans
        _refresh()


# --- Petits morceaux de HTML pour les panneaux (textes déjà échappés par l'appelant) --------


def panel_head(title: str, guide: list[str] | None = None) -> str:
    """Titre d'un panneau. Avec `guide`, le titre s'ouvre au clic sur une courte aide
    « How to read » (élément HTML <details> : marche sans JavaScript, au doigt comme à la
    souris)."""
    if not guide:
        return f'<div class="tr-panel-head" role="heading" aria-level="2">{escape(title)}</div>'
    items = "".join(f"<li>{item}</li>" for item in guide if item)
    return (
        f'<details class="tr-help"><summary class="tr-panel-head">'
        f'<span role="heading" aria-level="2">{escape(title)}</span>'
        f'<span class="tr-how">How to read</span></summary>'
        f'<ul class="tr-help-body">{items}</ul></details>'
    )


def panel(title: str, body: str, note: str = "", guide: list[str] | None = None) -> str:
    """Un panneau blanc : titre (et son aide), contenu, note grise facultative."""
    foot = f'<div class="tr-panel-note">{note}</div>' if note else ""
    return f'<div class="tr-panel">{panel_head(title, guide)}{body}{foot}</div>'


def table(
    headers: list[str],
    rows: list[list[str | tuple[str, str]]],
    right: set[int] | None = None,
    wrap: set[int] | None = None,
    scroll: bool = False,
    wide_only: set[int] | None = None,
) -> str:
    """Tableau compact ; `right` : colonnes alignées à droite (nombres), `wrap` : colonnes dont
    le texte peut passer à la ligne (les autres restent sur une ligne), `scroll` : tableau long
    qui défile sous son en-tête, `wide_only` : colonnes masquées sur téléphone. Une cellule peut
    être un couple (texte, classe CSS)."""
    right, wrap, wide_only = right or set(), wrap or set(), wide_only or set()

    def cell(tag: str, index: int, content: str | tuple[str, str]) -> str:
        extra = ""
        if isinstance(content, tuple):  # (texte, classe CSS en plus)
            content, extra = content
        flags = (
            ("tr-right", index in right),
            ("tr-wrap", index in wrap),
            ("tr-wide-only", index in wide_only),
            (extra, bool(extra)),
        )
        classes = " ".join(name for name, on in flags if on)
        return (
            f'<{tag} class="{classes}">{content}</{tag}>'
            if classes
            else f"<{tag}>{content}</{tag}>"
        )

    head = "".join(cell("th", i, escape(h)) for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(cell("td", i, c) for i, c in enumerate(row)) + "</tr>" for row in rows
    )
    html = f'<table class="tr-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
    return f'<div class="tr-scroll">{html}</div>' if scroll else html


def signed(value: float, text: str) -> str:
    """Texte coloré selon le signe de la valeur : vert si elle monte, rouge si elle baisse."""
    css = "tr-up" if value > 0 else "tr-down" if value < 0 else "tr-flat"
    return f'<span class="{css}">{escape(text)}</span>'


def signed_number(value: float, decimals: int, suffix: str = "") -> str:
    """Nombre signé et coloré, arrondi d'abord : +0,003 s'affiche « 0.00 » en gris, pas
    « +0.00 » en vert."""
    if pd.isna(value):
        return en(value)
    shown = round(float(value), decimals) + 0.0  # + 0.0 : pas de « −0 »
    return signed(shown, en(shown, decimals, sign=shown != 0) + suffix)


def demand_tag(signal: str) -> str:
    """Étiquette colorée du signal de demande."""
    label, css = {ad.WEAK: ("Weaker", "tr-weak"), ad.STRONG: ("Stronger", "tr-strong"),
                  ad.NORMAL: ("Normal", "tr-normal")}.get(signal, ("n/a", "tr-normal"))  # fmt: skip
    return f'<span class="tr-tag {css}">{label}</span>'


# Une page détaillée peut être affichée dans une autre (parties « For experts ») : son titre
# devient alors un simple intertitre.
_EMBEDDED: contextvars.ContextVar[bool] = contextvars.ContextVar("embedded", default=False)
VIEWS_DIR = Path(__file__).resolve().parents[2] / "app" / "vues"


def page_header(title: str, intro: str) -> None:
    """Titre de la page et une phrase d'introduction (HTML déjà échappé par l'appelant)."""
    if site_mode() == FINANCE:
        intro = FINANCE_INTROS.get(title, intro)
        title = FINANCE_PAGES.get(title, title)
    if not _EMBEDDED.get():
        st.title(title)
    st.markdown(f'<p class="tr-intro">{intro}</p>', unsafe_allow_html=True)


def embed(name: str) -> None:
    """Affiche ici la page détaillée app/vues/<name>.py, sans son titre."""
    token = _EMBEDDED.set(True)
    try:
        runpy.run_path(str(VIEWS_DIR / f"{name}.py"), run_name=f"embedded_{name}")
    finally:
        _EMBEDDED.reset(token)


def link(page: str, label: str) -> None:
    """Lien vers une autre page du site. Une page lancée seule (tests, aperçu d'une page) n'a pas
    de menu : le lien est alors omis au lieu de faire échouer la page."""
    if site_mode() == FINANCE:  # les noms de pages du mode Finance
        for game, finance in FINANCE_PAGES.items():
            label = label.replace(game, finance)
    try:
        st.page_link(page, label=label, icon=":material/arrow_forward:", query_params=link_params())
    except StreamlitAPIException:
        pass


def arena_link(
    cusip: object, day: object, label: str, finance: str = "See the auction replay"
) -> None:
    """Lien qui ouvre la salle des ventes directement sur cette adjudication."""
    try:
        st.page_link(
            "vues/arena.py", label=words(label, finance),
            icon=words(":material/gavel:", ":material/show_chart:"),
            query_params=link_params(lot=str(cusip), date=f"{pd.Timestamp(day):%Y-%m-%d}"),
        )  # fmt: skip
    except StreamlitAPIException:
        pass


def next_step(page: str, label: str, text: str) -> None:
    """Fin de page : une phrase et le lien vers l'étape suivante du parcours."""
    with st.container(key=f"next_{page.rsplit('/', 1)[-1].removesuffix('.py')}"):
        st.markdown(f'<div class="tr-next-text">{text}</div>', unsafe_allow_html=True)
        link(page, label)


def box(name: str, title: str, guide: list[str] | None = None) -> object:
    """Panneau blanc qui peut contenir des éléments Streamlit (graphiques, menus) : son titre et
    son aide « How to read » sont écrits, le conteneur est rendu pour la suite (`with`)."""
    container = st.container(border=True, key=f"panel_{name}")
    container.markdown(panel_head(title, guide), unsafe_allow_html=True)
    return container


def stats(items: list[tuple[str, str]], three: bool = False) -> str:
    """Tuiles de chiffres : (valeur, texte) ; textes déjà échappés par l'appelant."""
    tiles = "".join(
        f'<div class="tr-stat"><div class="tr-value">{value}</div>'
        f'<div class="tr-text">{text}</div></div>'
        for value, text in items
    )
    return f'<div class="tr-stats{" tr-three" if three else ""}">{tiles}</div>'


def chance_sentence(below: float) -> str:
    """« 7 in 10 chance of below-usual demand » ; en mode Finance, « 70% chance of… »."""
    count, sentence = ad.chance_words(below)
    if site_mode() == FINANCE:
        sentence = sentence.replace(f"{count} in 10 chance", f"{count * 10}% chance")
    return sentence


GAUGE_WORDS = {"strong": "▲ More bids", "weak": "▼ Fewer bids", "even": "Too close to call"}


def gauge(count: int, side: str) -> str:
    """Mode Finance : un demi-cercle rempli à 70 %, « 70% » au centre, et ce qu'il annonce."""
    arc = "M 12 64 A 52 52 0 0 1 116 64"
    words = {
        "strong": "chance of more bids than usual",
        "weak": "chance of fewer bids than usual",
        "even": "a coin toss: more or fewer bids",
    }[side]
    return (
        f'<div class="tr-gauge tr-gauge-{side}">'
        f'<svg viewBox="0 0 128 74" role="img" aria-label="{count * 10}% {words}">'
        f'<path class="g-track" d="{arc}" fill="none" stroke-width="11" stroke-linecap="round"/>'
        f'<path class="g-arc" d="{arc}" fill="none" stroke-width="11" stroke-linecap="round"'
        f' pathLength="100" stroke-dasharray="{count * 10} 100"/>'
        f'<text class="g-value" x="64" y="58" text-anchor="middle">{count * 10}%</text>'
        f'<text class="g-small" x="64" y="72" text-anchor="middle">chance</text></svg>'
        f'<div class="tr-gauge-text">{escape(words.capitalize())}'
        f"<br><small>{GAUGE_WORDS[side]}</small></div></div>"
    )


def chance_row(below: float) -> str:
    """« 7 in 10 » : dix panneaux d'enchère dont 7 levés (dix points en mode Finance)."""
    if pd.isna(below):
        return ""
    count, sentence = ad.chance_words(below)
    side = "weak" if below > 0.5 else "strong"
    if count == 5:
        side = "even"
    if site_mode() == FINANCE:
        return gauge(count, side)
    marks = pixels.paddles(count)
    return (
        f'<div class="tr-chance tr-chance-{side}"><div class="tr-marks">{marks}</div>'
        f'<div class="tr-chance-text">{escape(sentence)}</div></div>'
    )


def small(text: str) -> None:
    """Petite note grise sous un graphique (HTML déjà échappé par l'appelant)."""
    st.markdown(f'<div class="tr-small">{text}</div>', unsafe_allow_html=True)


def upcoming_guide(more: bool = False, chances: bool = False) -> list[str]:
    """Aide « How to read » du tableau des enchères à venir (accueil et page détaillée)."""
    threshold = en(SIGNAL_THRESHOLD, 2)
    guide = [
        "<b>Forecast</b>: bid-to-cover expected by the average of 5 models, using only data"
        " public the evening before.",
        f"<b>Forecast</b>, small grey figures: the likely range, which held the result"
        f" {en(iv.LEVEL * 100, 0)}% of the time or more in past tests.",
        "<b>Usual</b>: average bid-to-cover of the last 3 auctions of the same maturity.",
        "<b>Difference</b> = Forecast − Usual. <b>Chance</b>: how often a result lands on that"
        " side of usual, given the model's past errors."
        if chances
        else f"<b>Difference</b> = Forecast − Usual. <b>Weaker</b> if −{threshold} or less,"
        f" <b>Stronger</b> if +{threshold} or more, otherwise <b>Normal</b>.",
        "<b>Size (est.)</b>: not announced yet, so the size of the previous auction is used.",
    ]
    if more:
        guide.append(
            "<b>Dealer share, Indirect share, Tail</b>: forecasts of the other measures. The"
            " Does it work? page shows how reliable each one is; the signal uses the"
            " bid-to-cover only."
        )
    return guide


def forecast_cell(prediction: float, low: float | None, high: float | None) -> str:
    """Prévision du bid-to-cover, avec sa fourchette en petit dessous quand elle existe."""
    if low is None or high is None or pd.isna(low) or pd.isna(high):
        return en(prediction, 2)
    return f'{en(prediction, 2)}<div class="tr-range">{ad.range_text(low, high)}</div>'


def upcoming_html(frame: pd.DataFrame, more: bool = False) -> str:
    """Tableau des enchères à venir ; `more` ajoute les prévisions des trois autres mesures."""
    chances = "chance_below" in frame
    last = "Chance" if chances else "Demand"
    headers = ["Date", "Auction", "Size", "Forecast", "Usual", "Difference", last]
    if more:
        headers += ["Dealer share", "Indirect share", "Tail"]
    rows = []
    for row in frame.itertuples():
        cells = [
            escape(date_en(row.auction_date, year=False)),
            f"<b>{escape(row.title)}</b>",
            escape(ad.amount(row.offering_amt, bool(row.offering_estimated))),
            forecast_cell(
                row.pred_btc, getattr(row, "low_btc", None), getattr(row, "high_btc", None)
            ),
            en(row.bench_mean3_btc, 2),
            signed_number(row.gap_btc, 3),  # 3 décimales : le signal porte sur l'écart exact
            cards.chance_text(row.chance_below, site_mode() == FINANCE)
            if chances
            else demand_tag(row.signal),
        ]
        if more:
            cells += [
                ad.format_target(row.pred_dealer_share, "dealer_share"),
                ad.format_target(row.pred_indirect_share, "indirect_share"),
                ad.format_target(row.pred_tail_bp, "tail_bp"),
            ]
        rows.append(cells)
    right = {2, 3, 4, 5} | ({7, 8, 9} if more else set())
    # « (est.) » passe à la ligne si besoin ; sur téléphone, taille, niveau habituel et écart
    # s'effacent, comme les trois autres mesures : restent date, enchère, prévision et chance.
    return table(headers, rows, right=right, wrap={1, 2}, wide_only={2, 4, 5, 7, 8, 9})


def chart(figure: go.Figure, height: int = 380, container: object = st) -> None:
    """Affiche un graphique, sans la barre d'outils de Plotly (elle cache le titre sur
    téléphone ; le zoom à la souris et le survol restent disponibles)."""
    container.plotly_chart(  # type: ignore[attr-defined]
        style(figure, height),
        width="stretch",
        config={"displayModeBar": False},
        # En mode Finance, pas les couleurs du thème sombre de Streamlit : celles du journal.
        theme=None if site_mode() == FINANCE else "streamlit",
    )


def date_en(value: pd.Timestamp, year: bool = True) -> str:
    """« Mon, Nov 16, 2026 », ou « Mon, Nov 16 » sans l'année."""
    text = f"{value:%a, %b} {value.day}"
    return f"{text}, {value.year}" if year else text


def day_en(text: object, year: bool = True) -> str:
    """Date ISO (2026-11-12) en « Nov 12, 2026 » (ou « Nov 12 ») ; « – » si absente."""
    try:
        day = pd.Timestamp(str(text))
    except (ValueError, TypeError):
        return "–"
    if pd.isna(day):
        return "–"
    return f"{day:%b} {day.day}, {day.year}" if year else f"{day:%b} {day.day}"


def moment_en(text: object) -> str:
    """Instant ISO avec fuseau (2026-11-14T23:17:00+00:00) en jour et heure de New York."""
    try:
        moment = pd.Timestamp(str(text)).tz_convert(NEW_YORK_TZ)
    except (ValueError, TypeError):  # illisible ou sans fuseau
        return "unknown"
    if pd.isna(moment):  # absent : None, NaN ou texte vide deviennent une date manquante
        return "unknown"
    return f"{date_en(moment)}, {moment:%I:%M %p} ET".replace(" 0", " ", 1)


def _refresh() -> None:
    from tresor import refresh

    with st.spinner("Downloading and computing…"):
        try:
            predictions, failure = refresh.light_refresh()
        except refresh.RefreshBusy:
            st.info("A refresh is already running. Try again in a minute.")
            return
        except refresh.ModelsUnavailable:
            st.warning("Models are not available right now. Please try again later.")
            return
        except Exception as error:  # l'application reste utilisable
            st.error(f"Refresh failed: {error}")
            return
    st.session_state["provisional"] = predictions
    message = "Provisional forecast ready, at the bottom of the first page."
    if failure:
        st.warning(f"Partial refresh ({failure}). {message}")
    else:
        st.success(message)
