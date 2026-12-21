"""Note de demande A à F d'une adjudication passée, contre les précédentes de sa propre série.

Le score fait la moyenne de deux écarts réduits : celui du bid-to-cover et celui de la part des
acheteurs indirects. Chaque écart se mesure contre les enchères précédentes de la même série,
jamais contre les suivantes : une note publiée ne change donc plus.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MEASURES = ("btc", "indirect_share")
CUTS = ((1.0, "A"), (0.35, "B"), (-0.35, "C"), (-1.0, "D"))  # en dessous : F
LONG = ("10Y", "20Y", "30Y")  # nouvelle émission et réouverture y sont deux séries distinctes
MINIMUM = 8  # enchères précédentes nécessaires pour noter
LIMIT = 3.0  # un écart extrême ne décide pas seul de la note
MEANING = {
    "A": "much stronger than usual",
    "B": "stronger than usual",
    "C": "in line with usual",
    "D": "weaker than usual",
    "F": "much weaker than usual",
}


def letter(score: float) -> str:
    """La note d'un score, vide s'il manque."""
    if pd.isna(score):
        return ""
    return next((name for cut, name in CUTS if score >= cut), "F")


def _window(family: str, bucket: str, new_long: bool) -> int:
    """Nombre d'enchères précédentes comparées : six mois de bills, un an de notes."""
    if family == "bill" and bucket != "52W":
        return 26
    return 8 if new_long else 12


def grade(auctions: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par adjudication réalisée de bills, notes et bonds : cusip, auction_date,
    score, grade (vide tant que la série est trop courte)."""
    done = auctions[
        auctions["family"].isin(["bill", "nominal_coupon"]) & auctions["btc"].notna()
    ].sort_values(["auction_date", "cusip"], kind="stable")
    done = done.assign(
        new_long=(done["family"] == "nominal_coupon")
        & done["maturity_bucket"].isin(LONG)
        & ~done["reopening"].fillna(False).astype(bool),
        score=np.nan,
    )
    keys = ["family", "maturity_bucket", "new_long"]
    for (family, bucket, new_long), part in done.groupby(keys):
        window = _window(str(family), str(bucket), bool(new_long))
        gaps = []
        for measure in MEASURES:
            values = part[measure].astype(float)
            past = values.shift(1).rolling(window, min_periods=MINIMUM)
            spread = past.std().where(lambda s: s > 0)
            gaps.append(((values - past.mean()) / spread).clip(-LIMIT, LIMIT))
        done.loc[part.index, "score"] = sum(gaps) / len(gaps)
    done["grade"] = done["score"].map(letter)
    return done[["cusip", "auction_date", "score", "grade"]].reset_index(drop=True)
