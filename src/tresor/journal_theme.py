"""Mode « Finance » : en clair, inspiré de Polymarket (cartes blanches, pourcentages en grand).

Papier crème, encre presque noire, titres à empattements, un seul accent (bleu encre) ; vert et
rouge restent réservés au signal. C'est le style du site avant le mode « Auction game »
(commit 38babd8), repris tel quel, avec en plus : les éléments ajoutés depuis (salle des
ventes, bouton « Mode »), et les composants de Streamlit remis en clair, car le thème de base
du site est désormais sombre. `colours` traduit les couleurs sombres des graphiques en leurs
équivalents clairs.
"""

from __future__ import annotations

import re

PAPER = "#FFFFFF"  # fond de page : blanc, comme Polymarket
PAPER_DARK = "#F3F4F6"  # puces, survols, encadrés
CARD = "#FEFEFE"  # cartes : blanches (un ton à part du fond, pour le mode nuit)
INK = "#1C2230"  # texte
INK_SOFT = "#4B5563"  # texte secondaire
MUTED = "#6B7280"  # notes
RULE = "#E5E7EB"  # filets des cartes
RULE_SOFT = "#F1F2F4"  # filets entre les lignes des tableaux
PRIMARY = "#1452F0"  # accent : bleu vif
NAVY = INK  # ancien nom, gardé pour les graphiques
ALERT = "#DC2626"
UP = "#15803D"
SERIES = ("#2a78d6", "#eb6834", "#7C3AED", "#059669")
GRID = "#F0F1F3"
WARN = "#B7791F"
UP_BG = "#E7F6EC"  # pastille « more bids »
DOWN_BG = "#FDECEC"  # pastille « fewer bids »
SANS = "Inter, sans-serif"
SIDE = "#F7F7F5"  # barre latérale : blanc cassé, comme une palette d'outils

FONT = "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"
# Une seule police, sans empattements : plus sobre (le nom SERIF est gardé pour le CSS repris).
SERIF = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"
JOURNAL_CSS = f"""
<style>
@import url('{FONT}');
p, li, label, td, th, input, textarea, summary, small, .stCaption,
[data-testid="stMarkdownContainer"], button p,
[data-testid="stNavSectionHeader"] {{ font-family: Inter, sans-serif !important; }}
/* Titres : à empattements, comme dans un journal. */
h1, h2, h3, h4, .tr-panel-head, .tr-step-title {{ font-family: {SERIF} !important;
  color: {INK}; }}
h1, h2, h3, h4 {{ font-weight: 600 !important; letter-spacing: -0.005em; }}
h1 {{ font-size: 2.1rem !important; padding: 0.2rem 0 0.3rem 0 !important; }}
h2 {{ font-size: 1.45rem !important; border-top: 1px solid {RULE}; padding-top: 0.6rem !important;
  margin-top: 0.8rem; }}
h3 {{ font-size: 1.2rem !important; }}
a {{ color: {PRIMARY}; }}
.block-container {{ padding-top: 2.4rem; padding-left: 2rem; padding-right: 2rem;
  max-width: none; }}
/* L'en-tête de Streamlit ne garde que son menu, sans fond : l'en-tête du site est en dessous. */
[data-testid="stHeader"] {{ background: transparent; height: 2.2rem; }}
/* En-tête du site, façon titre de journal : nom, date de mise à jour, filet double, rubriques. */
.st-key-topbar {{ background: transparent; border-bottom: 3px double {INK}; border-radius: 0;
  padding: 0.2rem 0 0 0; margin-bottom: 1.2rem; gap: 0.4rem; }}
.st-key-topnav {{ border-top: 1px solid {RULE}; padding-top: 0.1rem; flex-wrap: wrap;
  gap: 0.1rem 0.6rem !important; }}
.st-key-topnav [data-testid="stPageLink"] a {{ padding: 0.35rem 0.4rem; border-radius: 0;
  border-bottom: 2px solid transparent; background: transparent !important; }}
.st-key-topnav [data-testid="stPageLink"] a p,
.st-key-topnav [data-testid="stPageLink"] a span {{ color: {INK_SOFT} !important;
  font-family: Inter, sans-serif !important; font-size: 0.8rem; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.08em; }}
.st-key-topnav [data-testid="stPageLink"] a:hover p {{ color: {INK} !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a {{ border-bottom-color: {INK}; }}
.st-key-topnav [class*="st-key-nav_on_"] a p {{ color: {INK} !important; }}
.st-key-topnav [class*="st-key-nav_"],
.st-key-topnav > [data-testid="stLayoutWrapper"] {{ width: auto !important;
  flex: 0 0 auto !important; min-width: 0 !important; }}
.st-key-topbar button {{ background: transparent; border: 1px solid {RULE}; border-radius: 2px; }}
.st-key-topbar button p, .st-key-topbar button span {{ color: {INK} !important; }}
.st-key-topbar button:hover {{ background: {INK}; }}
.st-key-topbar button:hover p, .st-key-topbar button:hover span {{ color: {PAPER} !important; }}
.tr-topline {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 1rem;
  padding-bottom: 0.45rem; }}
.tr-topline .tr-logo {{ margin-right: -0.4rem; flex-shrink: 0; align-self: center; }}
.tr-topline .tr-brand {{ color: {INK}; font-family: {SERIF}; font-weight: 700; font-size: 2rem;
  letter-spacing: -0.02em; line-height: 1.1; }}
.tr-topline .tr-cast {{ color: {INK}; font-style: italic; font-weight: 500; }}
.tr-topline .tr-tagline {{ color: {INK_SOFT}; font-family: {SERIF}; font-style: italic;
  font-size: 1rem; }}
.tr-topline .tr-meta {{ color: {MUTED}; font-size: 0.8rem; text-transform: uppercase;
  letter-spacing: 0.06em; }}
.tr-topline .tr-alert {{ color: #9A5B00; font-size: 0.85rem; text-decoration: none; }}
.tr-topline .tr-alert:hover {{ text-decoration: underline; }}
/* Bandeau animé des enchères à venir : défile seul, s'arrête au survol. */
.tr-ticker {{ overflow: hidden; background: {CARD}; border-top: 1px solid {RULE};
  border-bottom: 1px solid {RULE}; margin-bottom: 0.9rem; white-space: nowrap; }}
.tr-track {{ display: inline-flex; animation: tr-scroll var(--tr-duration, 60s) linear infinite; }}
.tr-ticker:hover .tr-track {{ animation-play-state: paused; }}
.tr-tick {{ display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.55rem 1.1rem;
  border-right: 1px solid {RULE}; font-size: 0.85rem; color: {INK_SOFT};
  font-variant-numeric: tabular-nums; }}
.tr-tick b {{ color: {INK}; }}
@keyframes tr-scroll {{ from {{ transform: translateX(0); }}
  to {{ transform: translateX(-50%); }} }}
/* Carte « Next auction » : la une. Filet épais en haut, date en grand, à empattements. Seule la
   position bouge à l'arrivée, jamais l'opacité : en pause, la carte reste visible. */
.tr-hero {{ background: {CARD}; color: {INK}; border: 1px solid {RULE};
  border-top: 1px solid {RULE}; border-radius: 0; padding: 1rem 1.2rem 1.1rem 1.2rem;
  margin-bottom: 0.9rem; animation: tr-rise 0.6s ease-out; }}
.tr-hero .tr-kicker {{ color: {PRIMARY}; font-size: 0.75rem; font-weight: 700;
  letter-spacing: 0.1em; text-transform: uppercase; }}
.tr-hero .tr-when {{ font-family: {SERIF}; font-size: 2.3rem; font-weight: 700;
  letter-spacing: -0.015em; margin: 0.15rem 0 0 0; line-height: 1.12; }}
.tr-hero .tr-what {{ color: {INK_SOFT}; font-family: {SERIF}; font-style: italic;
  font-size: 1.1rem; margin-bottom: 0.7rem; }}
.tr-hero .tr-tag {{ font-size: 0.95rem; padding: 0.25rem 0.6rem; }}
.tr-hero .tr-line {{ color: {INK}; font-size: 0.92rem; margin-top: 0.7rem; line-height: 1.55; }}
.tr-hero .tr-foot {{ color: {MUTED}; font-size: 0.8rem; margin-top: 0.7rem; line-height: 1.45;
  border-top: 1px solid {RULE}; padding-top: 0.6rem; }}
.st-key-panel_gaps {{ animation: tr-rise 0.6s ease-out; }}
@keyframes tr-rise {{ from {{ transform: translateY(10px); }} to {{ transform: none; }} }}
@media (prefers-reduced-motion: reduce) {{
  .tr-track, .tr-hero, .st-key-panel_gaps {{ animation: none; }}
}}
.tr-intro {{ color: {INK_SOFT}; font-family: {SERIF}; font-size: 1.08rem; line-height: 1.5;
  margin: 0 0 1rem 0; }}
/* « How it works » : les cinq étapes, numérotées comme les chapitres d'un article. */
.tr-steps {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
  gap: 0 1.2rem; margin: 0.2rem 0 1.2rem 0; }}
.tr-step {{ border-top: 1px solid {RULE}; padding: 0.6rem 0 0.4rem 0; }}
.tr-step-n {{ font-family: {SERIF}; font-size: 1.9rem; font-weight: 700; color: {PRIMARY};
  line-height: 1; }}
.tr-step-title {{ font-weight: 600; font-size: 1.05rem; margin: 0.35rem 0 0.2rem 0; }}
.tr-step-text {{ color: {INK_SOFT}; font-size: 0.86rem; line-height: 1.5; }}
/* Fin de page : l'étape suivante du parcours. */
[class*="st-key-next_"] {{ background: {PAPER_DARK}; border-left: 3px solid {PRIMARY};
  border-radius: 0; padding: 0.8rem 1rem; margin: 1rem 0 1rem 0; }}
.tr-next-text {{ color: {INK}; font-family: {SERIF}; font-size: 1.02rem; }}
[class*="st-key-next_"] [data-testid="stPageLink"] a p {{ color: {PRIMARY} !important;
  font-weight: 600; }}
/* Accueil : ce que fait le site, en une phrase (le chapeau), et la légende du signal. */
.tr-welcome {{ display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1.6rem;
  margin: 0 0 1rem 0; }}
.tr-welcome-text {{ flex: 1 1 32rem; color: {INK}; font-family: {SERIF}; font-size: 0.98rem;
  line-height: 1.5; }}
.tr-legend {{ display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; color: {INK_SOFT};
  font-size: 0.82rem; }}
.tr-legend span {{ display: inline-flex; align-items: center; gap: 0.35rem; }}
/* Carte « Is the signal reliable? » sous la prochaine enchère. */
.tr-trust {{ padding: 0 0.9rem 0.2rem 0.9rem; }}
.tr-trust-row {{ display: flex; gap: 0.8rem; align-items: baseline; padding: 0.4rem 0;
  font-size: 0.86rem; color: {INK_SOFT}; line-height: 1.45; }}
.tr-trust-row + .tr-trust-row {{ border-top: 1px solid {RULE}; }}
.tr-trust-value {{ font-family: {SERIF}; font-size: 1.7rem; font-weight: 700; color: {INK};
  min-width: 3.8rem; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.tr-panel {{ background: {CARD}; border: 1px solid {RULE}; border-top: 1px solid {RULE};
  border-radius: 0; margin-bottom: 1rem; overflow-x: auto; }}
.tr-panel-head {{ font-weight: 600; font-size: 1.15rem; padding: 0.65rem 0.9rem 0.45rem 0.9rem; }}
.tr-panel-note {{ color: {MUTED}; font-size: 0.8rem; padding: 0.5rem 0.9rem 0.7rem 0.9rem; }}
details.tr-help > summary {{ list-style: none; cursor: pointer; display: flex;
  justify-content: space-between; align-items: baseline; gap: 0.6rem; }}
details.tr-help > summary::-webkit-details-marker {{ display: none; }}
.tr-how {{ color: {PRIMARY}; font-family: Inter, sans-serif; font-size: 0.75rem;
  font-weight: 600; white-space: nowrap; text-transform: uppercase; letter-spacing: 0.06em; }}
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
table.tr-table th {{ background: {CARD}; color: {INK}; font-weight: 600; font-size: 0.72rem;
  text-transform: uppercase; letter-spacing: 0.06em; padding: 0.5rem 0.55rem;
  border-bottom: 1px solid {RULE}; white-space: nowrap; }}
table.tr-table td {{ padding: 0.45rem 0.55rem; border-bottom: 1px solid {RULE_SOFT};
  white-space: nowrap; }}
table.tr-table tbody tr:hover td {{ background: {PAPER}; }}
table.tr-table td.tr-wrap {{ white-space: normal; }}
.tr-scroll {{ max-height: 30rem; overflow-y: auto; }}
.tr-scroll table.tr-table th {{ position: sticky; top: 0; z-index: 1; }}
table.tr-table tr:last-child td {{ border-bottom: none; }}
.tr-right {{ text-align: right; }}
.tr-up {{ color: {UP}; }}
.tr-down {{ color: {ALERT}; }}
.tr-flat {{ color: {MUTED}; }}
.tr-tag {{ display: inline-block; padding: 0.1rem 0.45rem; border-radius: 2px;
  font-size: 0.75rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }}
.tr-weak {{ background: #F7E1DE; color: #8E1B13; }}
.tr-strong {{ background: #DFEDE2; color: #1D5631; }}
.tr-normal {{ background: #EEF1F5; color: {INK_SOFT}; }}
.tr-grid {{ display: grid; grid-template-columns: 1.3fr 1fr 1fr; gap: 4px;
  padding: 0 0.9rem 0.2rem 0.9rem; font-size: 0.82rem; font-variant-numeric: tabular-nums; }}
.tr-grid .tr-cell {{ padding: 0.55rem 0.2rem; text-align: center; border-radius: 0; }}
.tr-grid .tr-label {{ padding: 0.55rem 0.2rem; color: {INK}; font-weight: 500; }}
.tr-grid .tr-colhead {{ text-align: center; color: {INK}; font-weight: 600; font-size: 0.72rem;
  text-transform: uppercase; letter-spacing: 0.06em; padding: 0.2rem 0; }}
.tr-better {{ background: #DFEDE2; color: #1D5631; }}
.tr-better-text {{ color: {UP}; }}
.tr-worse-text {{ color: {ALERT}; }}
.tr-unclear-text {{ color: {INK_SOFT}; }}
.tr-worse {{ background: #F7E1DE; color: #8E1B13; }}
.tr-unclear {{ background: #EEF1F5; color: {INK_SOFT}; }}
/* Chiffres clés : grands, à empattements, séparés par des filets verticaux. */
.tr-stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); }}
.tr-stats.tr-three {{ grid-template-columns: repeat(3, 1fr); }}
.tr-stats.tr-three .tr-stat {{ padding-right: 0.3rem; }}
.tr-stat {{ padding: 0.3rem 0.9rem 0.8rem 0.9rem; }}
.tr-stat + .tr-stat {{ border-left: 1px solid {RULE}; }}
.tr-stat .tr-value {{ font-family: {SERIF}; font-size: 2rem; font-weight: 700;
  letter-spacing: -0.01em; color: {INK}; font-variant-numeric: tabular-nums; }}
.tr-stat .tr-text {{ color: {INK_SOFT}; font-size: 0.82rem; line-height: 1.4; }}
.tr-dot {{ display: inline-block; width: 0.5rem; height: 0.5rem; border-radius: 50%;
  margin-right: 0.45rem; }}
[class*="st-key-panel"] {{ background: {CARD}; border: 1px solid {RULE} !important;
  border-top: 1px solid {RULE} !important; border-radius: 0; }}
/* Composants de Streamlit dans le même esprit : coins droits, filets fins. */
[data-testid="stExpander"] details {{ border-radius: 0; border-color: {RULE};
  background: {CARD}; }}
[data-testid="stExpander"] summary p {{ font-family: {SERIF} !important; font-size: 1.02rem;
  font-weight: 600; color: {INK}; }}
[data-testid="stPopover"] button, [data-testid="stBaseButton-secondary"] {{ border-radius: 2px; }}
@media (max-width: 1240px) {{
  .st-key-home_grid [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-home_grid [data-testid="stColumn"] {{ flex: 1 1 100% !important; min-width: 100%; }}
}}
@media (max-width: 640px) {{
  table.tr-table td, table.tr-table th {{ padding: 0.4rem 0.5rem; }}
  /* Téléphone : un en-tête court, onglets sur une ligne que l'on fait défiler au doigt. */
  .tr-topline .tr-tagline {{ display: none; }}
  .tr-topline .tr-brand {{ font-size: 1.6rem; }}
  .tr-topline .tr-meta {{ font-size: 0.7rem; }}
  .st-key-topbar [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: 0.5rem; }}
  .st-key-topbar [data-testid="stColumn"] {{ min-width: 0 !important; }}
  .st-key-topbar [data-testid="stColumn"]:last-child {{ flex: 0 0 auto !important;
    width: auto !important; }}
  .st-key-topbar [data-testid="stColumn"]:last-child button p {{ display: none; }}
  .st-key-topbar .st-key-topnav.st-key-topnav {{ flex-wrap: wrap !important;
    row-gap: 0 !important; }}
  .tr-welcome-text {{ font-size: 1rem; }}
  .tr-hero .tr-when {{ font-size: 1.8rem; }}
  .tr-stat + .tr-stat {{ border-left: none; }}
  /* Carte du jeu : les chiffres deux par deux, pour garder les boutons à portée de pouce. */
  .tr-hero .tr-stats {{ grid-template-columns: repeat(2, 1fr); }}
  .tr-hero .tr-stat {{ padding: 0.3rem 0.4rem 0.6rem 0; }}
  .tr-hero .tr-stat .tr-value {{ font-size: 1.5rem; }}
}}
</style>
"""

# Composants de Streamlit (le thème de base est sombre) : fond, textes, menus, champs, boutons,
# fenêtres, onglets, remis en clair. Et ce qui est apparu après le style d'origine.
WIDGETS_CSS = f"""
<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"],
[data-testid="stBottomBlockContainer"] {{ background: {PAPER} !important;
  background-image: none !important; color: {INK}; }}
.stApp p, .stApp li, .stApp label, .stApp span, .stApp summary, .stApp h1, .stApp h2,
.stApp h3, .stApp h4, [data-testid="stMarkdownContainer"] {{ color: inherit; }}
.stApp, .stApp label, [data-testid="stWidgetLabel"] p, [data-testid="stCaptionContainer"] {{
  color: {INK}; }}
[data-testid="stCaptionContainer"] p {{ color: {MUTED} !important; }}
[data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="base-input"],
.stApp input, .stApp textarea {{ background: {CARD} !important; color: {INK} !important;
  border-color: {RULE} !important; }}
[data-baseweb="select"] svg {{ fill: {INK_SOFT}; }}
[data-baseweb="popover"] > div, [data-baseweb="popover"] ul, [data-baseweb="menu"],
[data-testid="stPopoverBody"], [role="listbox"] {{ background: {CARD} !important;
  color: {INK} !important; }}
[data-baseweb="popover"] li, [role="option"] {{ color: {INK} !important; }}
[role="option"]:hover, [role="option"][aria-selected="true"] {{
  background: {PAPER_DARK} !important; }}
[data-testid="stPopoverBody"] *, [data-baseweb="popover"] * {{ color: {INK}; }}
[data-testid="stTooltipContent"] {{ background: {INK} !important; color: {PAPER} !important; }}
[data-testid="stBaseButton-secondary"], [data-testid="stPopoverButton"],
[data-testid="stBaseButton-tertiary"], [data-testid="stBaseButton-segmented_control"],
[data-testid="stBaseButton-segmented_controlActive"], [data-testid="stDownloadButton"] button {{
  background: {CARD} !important; color: {INK} !important; border: 1px solid {RULE} !important;
  clip-path: none !important; box-shadow: none !important; border-radius: 4px !important; }}
[data-testid="stBaseButton-segmented_controlActive"] {{ background: {PAPER_DARK} !important;
  border-color: {PRIMARY} !important; }}
[data-testid="stBaseButton-secondary"] p, [data-testid="stPopoverButton"] p,
[data-testid="stBaseButton-tertiary"] p, [data-testid="stBaseButton-segmented_control"] p,
[data-testid="stBaseButton-segmented_controlActive"] p, [data-testid="stDownloadButton"] p {{
  color: {INK} !important; text-transform: none !important; letter-spacing: 0 !important; }}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stPopoverButton"]:hover {{
  border-color: {PRIMARY} !important; }}
[data-testid="stBaseButton-primary"] {{ background: {PRIMARY} !important;
  border-color: {PRIMARY} !important;
  clip-path: none !important; box-shadow: none !important; border-radius: 4px !important; }}
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primary"] span {{
  color: #FFFFFF !important; text-transform: none !important; letter-spacing: 0 !important; }}
[data-testid="stExpander"] details, [data-testid="stExpander"] summary {{
  background: {CARD} !important; color: {INK} !important; }}
[data-testid="stTabs"] [role="tab"] p {{ color: {INK_SOFT}; }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{ color: {INK}; }}
[data-baseweb="radio"] div, [data-baseweb="checkbox"] div {{ border-color: {INK_SOFT}; }}
[data-testid="stPageLink"] a p, [data-testid="stPageLink"] a span {{ color: {PRIMARY} !important; }}
.st-key-topnav [data-testid="stPageLink"] a p {{ color: {INK_SOFT} !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a p {{ color: {INK} !important; }}
.st-key-topbar button {{ background: {CARD} !important; }}
.st-key-topbar button:hover p, .st-key-topbar button:hover span {{ color: {INK} !important; }}
/* Champs et boutons à bascule (Streamlit 1.67 : composants react-aria). */
.stApp [data-testid="stSelectbox"] [data-rac], .stApp [data-testid="stMultiSelect"] [data-rac],
.stApp [data-testid="stDateInput"] [data-rac], .stApp [data-testid="stNumberInput"] [data-rac],
.stApp [data-testid="stTextInput"] [data-rac] {{ background-color: {CARD} !important;
  color: {INK} !important; border-color: {RULE} !important; }}
.react-aria-Popover, .react-aria-ListBox, .react-aria-Popover [role="listbox"],
.react-aria-Popover [role="dialog"] {{ background: {CARD} !important; color: {INK} !important;
  border-color: {RULE} !important; }}
.react-aria-Popover [role="option"] {{ color: {INK} !important; }}
.react-aria-Popover [role="option"][data-focused], .react-aria-Popover [role="option"]:hover,
.react-aria-Popover [role="option"][data-selected] {{ background: {PAPER_DARK} !important; }}
body [data-variant="segmented_control"], body [data-variant="pills"] {{
  background: {CARD} !important; color: {INK_SOFT} !important; border-color: {RULE} !important; }}
body [data-variant="segmented_control"] *, body [data-variant="pills"] * {{
  color: inherit !important; }}
body [data-variant="segmented_control"][aria-checked="true"],
body [data-variant="pills"][aria-checked="true"] {{ background: {PRIMARY} !important;
  color: #FFFFFF !important; border-color: {PRIMARY} !important; }}
.stApp [role="switch"] {{ border-color: {RULE}; }}
/* Boutons radio (menu « Mode ») et interrupteurs, aux couleurs du mode. */
[data-testid="stRadioOption"] > div:first-of-type > div:first-child {{
  background: {CARD} !important;
  border: 1.5px solid {MUTED} !important; }}
[data-testid="stRadioOption"][data-selected] > div:first-of-type > div:first-child {{
  background: {PRIMARY} !important; border-color: {PRIMARY} !important; }}
[data-testid="stCheckbox"] label > div:nth-child(2) {{ background: {RULE} !important; }}
[data-testid="stCheckbox"] label > div:nth-child(2) > div {{ background: {CARD} !important;
  box-shadow: 0 1px 2px rgba(17, 24, 39, .25); }}
[data-testid="stCheckbox"] label[data-selected] > div:nth-child(2) {{
  background: {PRIMARY} !important; }}
.stApp code, [data-testid="stPopoverBody"] code {{ background: {PAPER_DARK} !important;
  color: {PRIMARY} !important; border-radius: 3px; }}
.st-key-arena iframe {{ width: 100%; border: 0; display: block; }}
.tr-sprite {{ display: none !important; }}
.tr-logo-full {{ height: 30px; width: auto; display: block; margin-right: 0.4rem; }}
@media (max-width: 640px) {{ .tr-logo-full {{ height: 24px; }} }}
/* Sobre et compact : pas d'italique, filets fins, titres plus petits, moins de majuscules. */
.stApp, .stApp p, .stApp li, .stApp td, .stApp th, .stApp label {{ font-family: {SANS}; }}
.stApp em, .stApp i, .tr-topline .tr-cast, .tr-topline .tr-tagline, .tr-hero .tr-what {{
  font-style: normal !important; }}
h1 {{ font-size: 1.6rem !important; font-weight: 650 !important; letter-spacing: -0.01em; }}
h2 {{ font-size: 1.15rem !important; border-top: 1px solid {RULE}; }}
h3 {{ font-size: 1rem !important; }}
.st-key-topbar {{ border-bottom: 1px solid {RULE} !important; background: transparent;
  margin-bottom: 1rem; }}
.st-key-topnav {{ border-top: 1px solid {RULE} !important; }}
.st-key-topnav [data-testid="stPageLink"] a p {{ text-transform: none !important;
  letter-spacing: 0 !important; font-size: 0.88rem !important; font-weight: 500 !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a {{ border-bottom-color: {PRIMARY} !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a p {{ color: {PRIMARY} !important; }}
.tr-topline .tr-brand {{ font-size: 1.25rem !important; font-weight: 650;
  letter-spacing: -0.01em; }}
.tr-topline .tr-tagline {{ font-size: 0.85rem; color: {MUTED}; }}
.tr-topline .tr-meta {{ text-transform: none; letter-spacing: 0; font-size: 0.78rem; }}
.tr-intro {{ font-size: 0.92rem !important; color: {INK_SOFT} !important; max-width: 60rem;
  margin-bottom: 0.8rem; }}
.tr-panel, .tr-hero, .tr-stats {{ border: 1px solid {RULE} !important;
  border-radius: 6px !important;
  box-shadow: 0 1px 2px rgba(17, 24, 39, .04); }}
.tr-panel-head {{ font-size: 0.98rem !important; font-weight: 600; }}
.tr-hero .tr-kicker {{ color: {MUTED} !important; }}
.tr-hero .tr-when {{ font-size: 1.7rem !important; font-weight: 650 !important; }}
.tr-hero .tr-what {{ font-size: 0.92rem !important; color: {MUTED} !important; }}
.tr-step {{ border-top: 1px solid {RULE} !important; }}
.tr-table th {{ border-bottom: 1px solid {RULE} !important; color: {MUTED}; }}
.tr-tag {{ border-radius: 4px; text-transform: none !important; letter-spacing: 0 !important;
  font-weight: 600 !important; }}
[class*="st-key-next_"] {{ background: {CARD} !important; border: 1px solid {RULE};
  border-left: 3px solid {PRIMARY}; border-radius: 6px; }}
.tr-next-text {{ font-size: 0.92rem !important; }}
/* Le jeu n'a pas sa place dans ce mode : ses liens et encadrés sont masqués. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-nav_"][class*="_jeu"]),
[class*="st-key-nav_off_jeu"], [class*="st-key-nav_on_jeu"], [class*="st-key-next_jeu"] {{
  display: none !important; }}
.tr-hero.tr-with-sprite .tr-when, .tr-hero.tr-with-sprite .tr-what,
.tr-hero.tr-with-sprite .tr-kicker {{ padding-right: 0 !important; }}
/* Le sélecteur de style, tout en haut à gauche (mêmes effets que dans le mode jeu). */
[data-testid="stHeader"] {{ background: transparent !important; height: 2.2rem !important; }}
.st-key-stylebar {{ margin: 0 0 1rem 0; }}
.st-key-stylebar [role="radiogroup"] {{ border-radius: 6px;
  animation: tr-pulse-fin 2.4s ease-in-out infinite; }}
.st-key-stylebar [data-variant="segmented_control"] {{ padding: 0.7rem 1.4rem !important;
  transition: transform .15s ease, background .2s ease; }}
.st-key-stylebar [data-variant="segmented_control"]:hover {{ transform: translateY(-2px); }}
.st-key-stylebar [data-variant="segmented_control"] p {{ font-weight: 600; font-size: 1.05rem; }}
.st-key-stylebar:hover [role="radiogroup"] {{ animation: none; }}
.tr-switch-hint {{ color: {INK_SOFT}; font-size: 0.95rem; font-weight: 600; white-space: nowrap;
  margin-left: 0.4rem; }}
.tr-switch-hint .tr-arrow {{ display: inline-block; color: {PRIMARY};
  animation: tr-nudge 1.3s ease-in-out infinite; }}
@keyframes tr-pulse-fin {{ 0%, 100% {{ box-shadow: 0 0 0 0 rgba(29, 63, 114, .35); }}
  60% {{ box-shadow: 0 0 0 8px rgba(29, 63, 114, 0); }} }}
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

# Finitions du mode Finance, chargées en dernier : compactes, sobres, sans effet.
FINISH_CSS = f"""
<style>
.stApp .tr-up, .stApp .tr-better-text {{ color: {UP}; }}
.stApp .tr-down, .stApp .tr-worse-text {{ color: {ALERT}; }}
.stApp .tr-flat {{ color: {MUTED}; }}
.stApp .tr-weak, .stApp .tr-worse {{ color: #8E1B13; }}
.stApp .tr-strong, .stApp .tr-better {{ color: #1D5631; }}
.stApp .tr-normal, .stApp .tr-unclear {{ color: {INK_SOFT}; }}
.stApp .tr-how {{ color: {MUTED}; text-transform: none; letter-spacing: 0; font-weight: 500; }}
.tr-dot {{ flex-shrink: 0; }}
@media (min-width: 641px) {{
  .block-container {{ padding: 1rem 2rem 3rem 2rem !important; max-width: 1320px !important;
    margin: 0 auto; }}
}}
/* Tableaux : en-têtes discrets, de l'air, chiffres alignés. */
table.tr-table th {{ text-transform: none; letter-spacing: 0; font-size: 0.78rem;
  font-weight: 500; color: {MUTED}; padding: 0.55rem 0.9rem; }}
table.tr-table td {{ padding: 0.55rem 0.9rem; }}
/* Panneaux et volets : la même forme partout. */
[class*="st-key-panel"], [data-testid="stExpander"] details {{ border-radius: 6px !important; }}
[class*="st-key-panel"] {{ box-shadow: 0 1px 2px rgba(17, 24, 39, .04); }}
.tr-panel .tr-stats, [class*="st-key-panel"] .tr-stats {{ border: 0 !important;
  box-shadow: none !important; }}
.tr-stat .tr-value {{ font-size: 1.6rem; font-weight: 600; }}
.stApp h3 {{ font-size: 1.25rem !important; }}
/* Le choix du style reste en haut à gauche, à sa juste taille. */
.st-key-stylebar {{ margin: 0 0 0.5rem 0; }}
.st-key-stylebar [role="radiogroup"], .tr-switch-hint .tr-arrow {{ animation: none; }}
.st-key-stylebar [data-variant="segmented_control"] {{ padding: 0.35rem 0.9rem !important; }}
.st-key-stylebar [data-variant="segmented_control"]:hover {{ transform: none; }}
.st-key-stylebar [data-variant="segmented_control"] p {{ font-size: 0.86rem; }}
.tr-switch-hint {{ font-size: 0.82rem; font-weight: 400; color: {MUTED}; }}
/* Sélections : bleu marine partout. */
body [data-variant="pills"][aria-pressed="true"] {{ background: {PRIMARY} !important;
  color: #FFFFFF !important; border-color: {PRIMARY} !important; }}
.react-aria-SelectionIndicator {{ background-color: {PRIMARY} !important; }}
.react-aria-Popover, [data-testid="stPopoverBody"] {{ border: 1px solid {RULE} !important;
  box-shadow: 0 8px 24px rgba(17, 24, 39, .12) !important; border-radius: 6px !important; }}
[data-testid="stTooltipIcon"] svg {{ stroke: {MUTED}; }}
.tr-grade {{ border-radius: 4px; border-width: 1.5px; }}
.tr-form-marks span {{ border-radius: 3px; }}
.stApp .tr-lead h1 {{ font-weight: 650 !important; letter-spacing: -0.02em; }}
</style>
"""


# Couche finale du mode Finance, inspirée de Polymarket : fond blanc, cartes arrondies à filet
# gris, gros chiffres en gras, puces arrondies, pastilles vertes et rouges, bleu vif en accent.
POLY_CSS = f"""
<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
  background: {PAPER} !important; }}
.stApp h1, .stApp h2, .stApp h3, .tr-panel-head {{ color: {INK}; letter-spacing: -0.015em; }}
.stApp h2 {{ border-top: 0 !important; font-weight: 700 !important; }}
.stApp .tr-lead h1 {{ font-size: 2.15rem !important; font-weight: 700 !important;
  letter-spacing: -0.025em; }}
.tr-lead p, .tr-intro {{ color: {MUTED} !important; }}
/* En-tête : blanc, le nom en gras, onglets soulignés en noir. */
.tr-topline .tr-brand {{ font-weight: 700 !important; }}
.st-key-topnav.st-key-topnav {{ background: {PAPER} !important; border-top: 0 !important;
  border-bottom: 1px solid {RULE} !important; }}
.st-key-topnav [data-testid="stPageLink"] a {{ border-bottom: 2px solid transparent !important;
  padding: 0.55rem 0.5rem !important; }}
.st-key-topnav [data-testid="stPageLink"] a p {{ color: {MUTED} !important;
  font-weight: 600 !important; font-size: 0.92rem !important; }}
.st-key-topnav [data-testid="stPageLink"] a:hover p {{ color: {INK} !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a {{ border-bottom-color: {INK} !important; }}
.st-key-topnav [class*="st-key-nav_on_"] a p {{ color: {INK} !important; }}
/* Cartes : coins arrondis, filet gris, ombre à peine visible. */
.tr-panel, .tr-hero, [class*="st-key-panel"], [data-testid="stExpander"] details {{
  border: 1px solid {RULE} !important; border-radius: 14px !important;
  box-shadow: 0 1px 3px rgba(16, 24, 40, .05) !important; background: {CARD} !important; }}
.tr-panel-head {{ font-size: 1.02rem !important; font-weight: 700 !important; }}
.tr-hero {{ padding: 1.1rem 1.2rem !important; }}
.tr-hero .tr-kicker {{ color: {MUTED} !important; font-size: 0.78rem; letter-spacing: 0.02em;
  text-transform: none; font-weight: 600; }}
.tr-hero .tr-when {{ font-size: 1.6rem !important; font-weight: 700 !important; }}
.tr-hero .tr-line {{ color: {INK_SOFT}; }}
.tr-help-body {{ background: {PAPER_DARK} !important; border-left: 0 !important;
  border-radius: 10px; }}
[class*="st-key-next_"] {{ background: {PAPER_DARK} !important; border: 0 !important;
  border-radius: 14px !important; }}
[class*="st-key-next_"] [data-testid="stPageLink"] a p {{ color: {PRIMARY} !important; }}
/* Boutons : arrondis ; le principal en bleu vif. */
[data-testid="stBaseButton-secondary"], [data-testid="stPopoverButton"],
[data-testid="stBaseButton-tertiary"], [data-testid="stDownloadButton"] button,
.st-key-topbar button {{ border-radius: 10px !important; border: 1px solid {RULE} !important;
  background: {CARD} !important; }}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stPopoverButton"]:hover,
.st-key-topbar button:hover {{ background: {PAPER_DARK} !important;
  border-color: {RULE} !important; }}
[data-testid="stBaseButton-secondary"] p, [data-testid="stPopoverButton"] p {{
  font-weight: 600 !important; }}
[data-testid="stBaseButton-primary"] {{ background: {PRIMARY} !important;
  border-color: {PRIMARY} !important; border-radius: 10px !important; }}
/* Puces de choix : grises et arrondies ; la choisie en noir. */
body [data-variant="segmented_control"], body [data-variant="pills"] {{
  background: {PAPER_DARK} !important; border: 0 !important; border-radius: 999px !important;
  color: {INK} !important; font-weight: 600; }}
body [role="radiogroup"]:has([data-variant="segmented_control"]) {{ gap: 6px !important;
  border: 0 !important; background: transparent !important; }}
body [data-variant="segmented_control"][aria-checked="true"],
body [data-variant="pills"][aria-checked="true"],
body [data-variant="pills"][aria-pressed="true"] {{ background: {INK} !important;
  color: #FFFFFF !important; border-color: {INK} !important; }}
body [data-variant="segmented_control"]:hover:not([aria-checked="true"]),
body [data-variant="pills"]:hover:not([aria-pressed="true"]) {{ background: #E9EBEF !important; }}
.react-aria-SelectionIndicator {{ background-color: {INK} !important; border-radius: 999px; }}
.stApp [data-testid="stSelectbox"] [data-rac] {{ border-radius: 10px !important; }}
[data-testid="stTabs"] [role="tab"] p {{ font-weight: 600; }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{ color: {INK} !important; }}
[data-testid="stTabs"] [data-baseweb="tab-highlight"], [data-testid="stTabs"] [role="tab"]
  [data-selected] {{ background-color: {INK} !important; }}
/* Pastilles : vert et rouge pâles, comme les boutons Yes / No. */
.tr-tag {{ border-radius: 8px !important; padding: 0.15rem 0.55rem !important; }}
.stApp .tr-strong, .stApp .tr-better {{ background: {UP_BG} !important; color: {UP} !important; }}
.stApp .tr-weak, .stApp .tr-worse {{ background: {DOWN_BG} !important;
  color: {ALERT} !important; }}
.stApp .tr-normal, .stApp .tr-unclear {{ background: {PAPER_DARK} !important; }}
.tr-grid .tr-cell {{ border-radius: 8px !important; font-weight: 600; }}
.tr-grade {{ border-radius: 8px !important; }}
.tr-form-marks span {{ border-radius: 6px !important; }}
.tr-stat .tr-value, .tr-result-value, .tr-trust-value {{ font-weight: 700 !important;
  letter-spacing: -0.02em; }}
table.tr-table tbody tr:hover td {{ background: {PAPER_DARK}; }}
.st-key-arena iframe {{ border: 1px solid {RULE} !important; border-radius: 14px;
  box-shadow: 0 1px 3px rgba(16, 24, 40, .05); }}
/* Enchères à venir : une carte chacune, le pourcentage en grand et sa pastille. */
.tr-lots {{ gap: 10px 12px !important; padding: 0.2rem 0.1rem 0.4rem 0.1rem; }}
.tr-lot {{ border: 1px solid {RULE} !important; border-radius: 14px; background: {CARD};
  transition: box-shadow .15s ease, transform .15s ease; }}
.tr-lot:hover {{ box-shadow: 0 4px 14px rgba(16, 24, 40, .08); transform: translateY(-1px); }}
.tr-lot summary {{ padding: 0.55rem 0.8rem !important; border-radius: 14px; }}
.tr-lot summary:hover, .tr-lot[open] summary {{ background: transparent !important; }}
.tr-lot-chance b {{ font-size: 1.35rem !important; font-weight: 700; color: {INK} !important;
  letter-spacing: -0.02em; }}
.tr-lot-chance small {{ display: inline-block !important; margin-top: 0.15rem;
  padding: 0.05rem 0.45rem; border-radius: 6px; font-weight: 600; font-size: 0.74rem !important;
  background: {PAPER_DARK}; color: {INK_SOFT} !important; }}
.tr-lot-strong .tr-lot-chance small {{ background: {UP_BG}; color: {UP} !important; }}
.tr-lot-weak .tr-lot-chance small {{ background: {DOWN_BG}; color: {ALERT} !important; }}
.tr-lot-more {{ border-top: 1px solid {RULE_SOFT}; margin: 0 0.8rem;
  padding: 0.6rem 0 0.8rem 0 !important; }}
/* Jauge de la prochaine enchère : un demi-cercle et le pourcentage au centre. */
.tr-gauge {{ display: flex; align-items: center; gap: 1rem; margin-top: 0.9rem; }}
.tr-gauge svg {{ width: 128px; height: 74px; flex: 0 0 auto; }}
.tr-gauge .g-track {{ stroke: {PAPER_DARK}; }}
.tr-gauge .g-value {{ fill: {INK}; font-size: 25px; font-weight: 700; font-family: {SANS}; }}
.tr-gauge .g-small {{ fill: {MUTED}; font-size: 11px; font-weight: 600; font-family: {SANS}; }}
.tr-gauge-strong .g-arc {{ stroke: {UP}; }}
.tr-gauge-weak .g-arc {{ stroke: {ALERT}; }}
.tr-gauge-even .g-arc {{ stroke: {MUTED}; }}
.tr-gauge-text {{ font-size: 1rem; font-weight: 600; color: {INK}; line-height: 1.35; }}
.tr-gauge-text small {{ display: inline-block; margin-top: 0.35rem; padding: 0.1rem 0.5rem;
  border-radius: 6px; font-size: 0.78rem; font-weight: 600; }}
.tr-gauge-strong small {{ background: {UP_BG}; color: {UP}; }}
.tr-gauge-weak small {{ background: {DOWN_BG}; color: {ALERT}; }}
.tr-gauge-even small {{ background: {PAPER_DARK}; color: {INK_SOFT}; }}
@media (prefers-reduced-motion: reduce) {{ .tr-lot {{ transition: none; }}
  .tr-lot:hover {{ transform: none; }} }}
@media (max-width: 640px) {{
  .stApp .tr-lead h1 {{ font-size: 1.5rem !important; }}
  .tr-gauge svg {{ width: 108px; height: 63px; }}
  .tr-lot summary {{ padding: 0.5rem 0.6rem !important; }}
  .st-key-topnav [data-testid="stPageLink"] a {{ border-bottom-width: 2px !important; }}
  .st-key-topnav [data-testid="stPageLink"] a p {{ font-size: 0.7rem !important;
    white-space: nowrap !important; letter-spacing: -0.01em !important; }}
}}
</style>
"""

LOGO = (
    '<svg class="tr-logo" aria-label="CoverCast logo" width="30" height="30" viewBox="0 0 76 76">'
    '<rect x="0" y="0" width="76" height="76" rx="18" fill="#1A1A1A"/>'
    '<rect x="15" y="40" width="12" height="22" rx="2" fill="#FFFFFF"/>'
    '<rect x="32" y="28" width="12" height="34" rx="2" fill="#FFFFFF"/>'
    '<rect x="50.5" y="17.5" width="11" height="43" rx="2" fill="none" stroke="#FFFFFF"'
    ' stroke-width="3" stroke-dasharray="5 4"/></svg>'
)

# Couleurs des graphiques : chaque couleur du mode sombre et son équivalent sur papier.
DARK_TO_LIGHT = {
    "#0B1220": PAPER, "#0F1828": PAPER_DARK, "#111B2E": CARD, "#16233A": PAPER_DARK,
    "#EFE3C8": INK, "#ECE6D8": INK, "#B9B2A3": INK_SOFT, "#7E889A": MUTED, "#25334C": RULE,
    "#1B2740": RULE_SOFT, "#1D2A42": GRID, "#D9A441": PRIMARY, "#C9A45C": PRIMARY,
    "#E0675C": ALERT, "#B4544B": ALERT, "#34C48B": UP, "#E0A646": WARN,
    "#0F1726": CARD, "#16213A": PAPER_DARK, "#1F2B40": RULE, "#56607A": MUTED,
    "#3A4862": MUTED, "#E6B65A": "#0F3FC0", "#7A3530": ALERT, "#A58BF0".lower(): SERIES[2],
    "rgba(11, 18, 32, .94)": "rgba(255, 253, 249, .97)",
    "rgba(11, 18, 32, .9)": "rgba(255, 253, 249, .95)", "#131E33": PAPER_DARK,
    "#0C1322": PAPER_DARK, "#1F2D4A": PAPER_DARK, "#0A0F1A": PAPER_DARK,
    "#4F9BE8": SERIES[0], "#E3A04F": SERIES[1], "#A58BF0": SERIES[2], "#3CC5A8": SERIES[3],
}  # fmt: skip
_RGBA = re.compile(r"rgba\(\s*(201|217)\s*,\s*164\s*,\s*(92|65)\s*,\s*([0-9.]+)\s*\)")


# Salle des ventes en mode Finance : titres à empattements, comme sur le reste du site.
ARENA_CSS = f"""
<style>
body.finance .lot .name, body.finance .banner, body.finance .sold-stamp .word {{
  font-family: {SERIF} !important; }}
body.finance .stage.sold {{ color: #FFFFFF; }}
body.finance button:hover:not(:disabled) {{ background: {PAPER_DARK}; }}
body.finance button.primary:hover:not(:disabled) {{ background: #0F3FC0; }}
body.finance {{ --mono: Inter, system-ui, sans-serif; font-variant-numeric: tabular-nums; }}
body.finance .call {{ display: none; }}
</style>
"""


def arena(html: str) -> str:
    """La page de la salle des ventes, en clair."""
    return colours(html).replace("</head>", ARENA_CSS + "</head>", 1)


_BY_COLOUR = {dark.lower(): light for dark, light in DARK_TO_LIGHT.items()}
_DARK = re.compile("|".join(map(re.escape, DARK_TO_LIGHT)), re.IGNORECASE)


def colours(text: str) -> str:
    """Le même texte (JSON d'un graphique, HTML), avec les couleurs claires du journal."""
    text = _DARK.sub(lambda m: _BY_COLOUR[m.group(0).lower()], text)
    return _RGBA.sub(lambda m: f"rgba(20, 82, 240, {min(float(m.group(3)), 0.3)})", text)


# Mode nuit du mode Finance : chaque couleur du jour et son équivalent sombre. Le CSS, les
# graphiques et la salle des ventes passent par `night`, une seule traduction pour tout le site.
DAY_TO_NIGHT = {
    PAPER: "#0C1018", CARD: "#151B26", SIDE: "#10141D", PAPER_DARK: "#1D2431",
    INK: "#E6E9EF", INK_SOFT: "#A7AFBD", MUTED: "#8A93A3", RULE: "#273041",
    RULE_SOFT: "#1C2330", GRID: "#1F2633", PRIMARY: "#6B95FF", "#0F3FC0": "#8EAEFF",
    UP: "#3DD27F", ALERT: "#F27272", WARN: "#E8B04F", UP_BG: "#12301F", DOWN_BG: "#3A1A1D",
    "#8E1B13": "#FFB4AE", "#1D5631": "#A1E8BA", "#F7E1DE": "#3A1F1D", "#DFEDE2": "#16301F",
    "#EEF1F5": "#1D2431", "#9A5B00": "#F0B44C", "#E9EBEF": "#273041",
    SERIES[0]: "#5B9BEA", SERIES[1]: "#F08A5D", SERIES[2]: "#A78BFA", SERIES[3]: "#34D3A0",
    "rgba(17, 24, 39,": "rgba(0, 0, 0,", "rgba(16, 24, 40,": "rgba(0, 0, 0,",
    "rgba(255, 253, 249,": "rgba(12, 16, 24,",
}  # fmt: skip
_BY_DAY = {day.lower(): dark for day, dark in DAY_TO_NIGHT.items()}
_DAY = re.compile(
    "|".join(map(re.escape, sorted(DAY_TO_NIGHT, key=len, reverse=True))), re.IGNORECASE
)


def night(text: str) -> str:
    """Le même texte (CSS, JSON d'un graphique, HTML), avec les couleurs du mode nuit."""
    return _DAY.sub(lambda m: _BY_DAY[m.group(0).lower()], text)
