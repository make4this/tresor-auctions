"""Application Streamlit : prévision des adjudications du Trésor américain (phase 9).

Lancement : `streamlit run app/streamlit_app.py` depuis la racine du dépôt.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Le code du projet est dans src/ : on le rend importable même sans installation du paquet
# (une seule fois : ce script est relancé à chaque interaction).
SOURCE = Path(__file__).resolve().parents[1] / "src"
if str(SOURCE) not in sys.path:
    sys.path.insert(0, str(SOURCE))

import streamlit as st  # noqa: E402
from fresh_project import load_fresh  # noqa: E402

# Après une mise à jour du dépôt, le code de src/ est relu s'il a changé (voir fresh_project).
load_fresh("tresor", SOURCE)

from tresor.app_ui import footer, page_style, restore_mode, run_page, top_bar  # noqa: E402

st.set_page_config(page_title="CoverCast · US Treasury auctions", page_icon="📈", layout="wide")

# Six pages, dans l'ordre des questions d'un visiteur : quelles enchères arrivent (et la salle
# des ventes pour les voir se dérouler), est-ce que ça marche (puis le jeu, pour essayer),
# comment ça marche, d'où viennent les données.
# Les anciennes pages détaillées (suivi, scores, historique, qualité) sont affichées dans ces
# pages, à la demande.
PAGES = [
    st.Page("vues/accueil.py", title="This week", default=True),
    st.Page("vues/arena.py", title="Auction Arena"),
    st.Page("vues/fiabilite.py", title="Does it work?"),
    st.Page("vues/jeu.py", title="Beat the model"),
    st.Page("vues/methodologie.py", title="How it works"),
    st.Page("vues/donnees.py", title="Data"),
]

# Les onglets sont dessinés dans le bandeau du site (app_ui.top_bar), pas par Streamlit.
page = st.navigation(PAGES, position="hidden")
restore_mode()
page_style()
top_bar(PAGES, page)
try:
    run_page(page)
finally:  # même quand une page s'arrête en route (fin de partie du jeu)
    footer()
