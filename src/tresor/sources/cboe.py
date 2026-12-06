"""CBOE : historique quotidien du VIX."""

from __future__ import annotations

import httpx
import pandas as pd

from tresor.http import fetch_text
from tresor.sources.raw import csv_to_raw_frame

VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
# Volatilité implicite des options sur l'ETF des Treasuries à 20 ans et plus (TLT) : une
# mesure gratuite de la volatilité des taux, proche de l'indice MOVE (payant). Depuis 2004.
VXTLT_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VXTLT_History.csv"


def fetch_vix(client: httpx.Client) -> pd.DataFrame:
    """Télécharge tout l'historique du VIX."""
    return csv_to_raw_frame(fetch_text(VIX_URL, client=client))


def fetch_vxtlt(client: httpx.Client) -> pd.DataFrame:
    """Télécharge tout l'historique du VXTLT (colonnes DATE, VXTLT)."""
    return csv_to_raw_frame(fetch_text(VXTLT_URL, client=client))
