"""Barre latérale du site : logo, choix du mode, pages, et jour ou nuit tout en bas.

Ce module ne fait que du texte (le logo en SVG et le CSS de la barre, pour chaque mode) : les
boutons et les liens sont posés par `app_ui.side_bar`.
"""

from __future__ import annotations

from types import ModuleType


def mark(background: str, bars: str, size: int = 30) -> str:
    """Logo de CoverCast, à plat : deux barres pleines (les dernières enchères) et une barre en
    pointillés (la prochaine, prévue), dans un carré arrondi."""
    return (
        f'<svg class="tr-mark" role="img" aria-label="CoverCast logo" width="{size}"'
        f' height="{size}" viewBox="0 0 32 32">'
        f'<rect width="32" height="32" rx="8" fill="{background}"/>'
        f'<rect x="7" y="15" width="5" height="10" rx="1.5" fill="{bars}"/>'
        f'<rect x="13.5" y="10" width="5" height="15" rx="1.5" fill="{bars}"/>'
        f'<rect x="20.75" y="6.75" width="4.5" height="17.5" rx="1.5" fill="none"'
        f' stroke="{bars}" stroke-width="1.5" stroke-dasharray="2.4 1.6"/>'
        "</svg>"
    )


def brand_html(logo: str) -> str:
    """Logo et nom, côte à côte."""
    return (
        f'<div class="tr-sb-brand">{logo}'
        '<span class="tr-sb-name">Cover<span class="tr-sb-cast">Cast</span></span></div>'
    )


def css(t: ModuleType, side: str, title_font: str, body_font: str, radius: str) -> str:
    """Style de la barre latérale avec les couleurs du thème `t` (module de couleurs)."""
    return f"""
<style>
section[data-testid="stSidebar"] {{ background: {side} !important;
  border-right: 1px solid {t.RULE}; min-width: 288px !important; max-width: 288px !important; }}
section[data-testid="stSidebar"] > div {{ background: {side} !important; }}
[data-testid="stSidebarHeader"] {{ height: 2.4rem; padding-bottom: 0; }}
[data-testid="stSidebarUserContent"] {{ padding: 0 0.9rem 1rem 0.9rem !important;
  min-height: calc(100vh - 2.6rem); display: flex; flex-direction: column; }}
[data-testid="stSidebarUserContent"] > div:first-child {{ flex: 1 1 auto; display: flex;
  flex-direction: column; }}
[data-testid="stSidebarUserContent"] > div:first-child > [data-testid="stVerticalBlock"] {{
  flex: 1 1 auto; gap: 0.35rem; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-sb_modes) {{ margin-bottom: 0.9rem; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-sb_foot) {{ margin-top: auto !important; }}
.st-key-sb_foot {{ padding-top: 0.8rem; border-top: 1px solid {t.RULE}; }}
.tr-sb-brand {{ display: flex; align-items: center; gap: 0.55rem; padding: 0 0.3rem 0.6rem; }}
.tr-sb-brand .tr-mark {{ flex-shrink: 0; display: block; }}
.tr-sb-name {{ font-family: {title_font} !important; font-size: 1.3rem; font-weight: 700;
  color: {t.INK} !important; letter-spacing: -0.01em; line-height: 1; }}
.tr-sb-cast {{ color: {t.PRIMARY} !important; }}
.tr-sb-label {{ font-family: {body_font} !important; font-size: 0.72rem; font-weight: 600;
  color: {t.MUTED} !important; text-transform: uppercase; letter-spacing: 0.08em;
  padding: 1rem 0.5rem 0.2rem !important; margin: 0 !important; line-height: 1.2; }}
/* Modes et jour/nuit : deux pastilles côte à côte, la choisie en foncé. */
.st-key-sb_modes, .st-key-sb_theme {{ gap: 0.3rem !important; background: {t.PAPER_DARK};
  border-radius: calc({radius} + 4px); padding: 0.25rem; flex-wrap: nowrap !important; }}
.st-key-sb_modes button, .st-key-sb_theme button {{ border-radius: {radius} !important;
  border: 0 !important; min-height: 2.3rem; padding: 0.3rem 0.4rem !important;
  background: transparent !important; box-shadow: none !important; }}
.st-key-sb_modes button p, .st-key-sb_theme button p {{ color: {t.INK_SOFT} !important;
  font-family: {body_font} !important; font-size: 0.8rem !important; font-weight: 600;
  white-space: nowrap; text-transform: none !important; letter-spacing: 0 !important; }}
.st-key-sb_modes button:hover p, .st-key-sb_theme button:hover p {{ color: {t.INK} !important; }}
.st-key-sb_modes button[kind="primary"], .st-key-sb_theme button[kind="primary"] {{
  background: {t.INK} !important; }}
.st-key-sb_modes button [data-testid="stIconMaterial"],
.st-key-sb_theme button [data-testid="stIconMaterial"] {{ color: {t.MUTED} !important;
  font-size: 1.05rem !important; }}
.st-key-sb_modes button[kind="primary"] p, .st-key-sb_theme button[kind="primary"] p,
.st-key-sb_modes button[kind="primary"] [data-testid="stIconMaterial"],
.st-key-sb_theme button[kind="primary"] [data-testid="stIconMaterial"] {{
  color: {side} !important; }}
/* Pages : une ligne par page, icône et nom, la page ouverte sur fond gris. */
[class*="st-key-sb_on_"] a, [class*="st-key-sb_off_"] a {{ border-radius: {radius} !important;
  padding: 0.5rem 0.6rem !important; gap: 0.65rem !important; background: transparent;
  transition: background .15s ease; }}
[class*="st-key-sb_off_"] a:hover {{ background: {t.PAPER_DARK} !important; }}
[class*="st-key-sb_on_"] a {{ background: {t.PAPER_DARK} !important; }}
[class*="st-key-sb_"] a p {{ color: {t.INK_SOFT} !important; font-family: {body_font} !important;
  font-size: 0.95rem !important; font-weight: 500; text-transform: none !important;
  letter-spacing: 0 !important; }}
[class*="st-key-sb_on_"] a p {{ color: {t.INK} !important; font-weight: 600; }}
[class*="st-key-sb_"] a [data-testid="stIconMaterial"] {{ color: {t.MUTED} !important;
  font-size: 1.25rem !important; }}
[class*="st-key-sb_on_"] a [data-testid="stIconMaterial"] {{ color: {t.PRIMARY} !important; }}
.tr-sb-note {{ font-family: {body_font} !important; font-size: 0.78rem;
  color: {t.MUTED} !important;
  padding: 0.2rem 0.5rem; margin: 0; }}
/* Bouton qui ouvre la barre repliée (sur téléphone surtout) : une pastille bien visible. */
[data-testid="stExpandSidebarButton"] {{ background: {t.PAPER_DARK} !important;
  border: 1px solid {t.RULE} !important; border-radius: {radius} !important;
  color: {t.INK} !important; width: 2.4rem; height: 2.4rem; }}
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {{
  color: {t.INK} !important; }}
@media (max-width: 767px) {{
  .tr-topline {{ padding-left: 3rem; min-height: 2.4rem; }}
}}
/* Sur ordinateur, le logo est dans la barre ; sur téléphone, la barre est repliée et le logo
   revient dans l'en-tête. */
@media (min-width: 768px) {{ .tr-topline .tr-mark, .tr-topline .tr-brand {{ display: none; }} }}
</style>
"""
