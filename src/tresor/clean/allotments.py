"""Répartition des acheteurs par catégorie (« investor class allotments ») en séries de marché.

Pour chaque émission, on calcule la part des fonds d'investissement et celle des étrangers dans
le montant émis hors Fed (le portefeuille de la Fed, SOMA, n'enchérit pas). Chaque part devient
une valeur de la série de sa maturité (« ic_funds_10y »...), datée du jour d'émission.

Point-in-time : le Trésor ne garde pas les dates de publication passées. Ses fichiers sont mis à
jour deux fois par mois, et les dernières versions montrent 1 à 2 semaines de retard ; on compte
prudemment chaque émission publique 45 jours après elle.
"""

from __future__ import annotations

import pandas as pd

PUBLICATION_LAG = pd.Timedelta(days=45)
SHARES = {"funds": "ic_funds", "foreign": "ic_foreign"}


def allotment_series(raw: pd.DataFrame | None, auctions: pd.DataFrame) -> pd.DataFrame:
    """Séries « ic_<catégorie>_<maturité> » au format long du marché (vide sans données)."""
    columns = ["source", "series", "date", "value", "available_at"]
    if raw is None or raw.empty:
        return pd.DataFrame(columns=columns)
    table = raw.assign(issue_date=pd.to_datetime(raw["issue_date"], format="%Y-%m-%d"))
    numbers = ["total", "soma", *SHARES]
    table[numbers] = table[numbers].apply(pd.to_numeric, errors="coerce")
    # La maturité vient des enchères nettoyées : même titre (CUSIP) et même jour d'émission.
    keys = auctions[["cusip", "issue_date", "maturity_bucket", "family"]].dropna()
    keys = keys[keys["family"].isin(["bill", "nominal_coupon"])].drop_duplicates(
        ["cusip", "issue_date"]
    )
    table = table.merge(keys, on=["cusip", "issue_date"], how="inner")
    outside_fed = (table["total"] - table["soma"]).where(lambda s: s > 0)
    parts = []
    for column, prefix in SHARES.items():
        parts.append(
            pd.DataFrame(
                {
                    "source": "treasury_investor_class",
                    "series": prefix + "_" + table["maturity_bucket"].str.lower(),
                    "date": table["issue_date"],
                    "value": table[column] / outside_fed,
                    "available_at": table["issue_date"] + PUBLICATION_LAG,
                }
            )
        )
    frame = pd.concat(parts, ignore_index=True).dropna(subset=["value"])
    # Deux émissions de même maturité le même jour (rare) : leur moyenne.
    return frame.groupby(["source", "series", "date"], as_index=False).agg(
        value=("value", "mean"), available_at=("available_at", "max")
    )[columns]
