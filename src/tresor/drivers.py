"""Pourquoi cette prévision ? L'écart entre la prévision et le niveau habituel, décomposé.

Pour chaque enchère à venir, on compare ses variables à celles des 3 dernières enchères de la
même maturité (celles qui font le niveau habituel). Les contributions SHAP des 5 modèles, en
moyenne, donnent trois effets dont la somme est exactement « prévision − niveau habituel » :

- `past_results` : les résultats récents, et ce que les modèles en pensaient (après un résultat
  hors norme, ils attendent un retour vers la normale) ;
- `size_calendar` : ce qui est mis en vente (montant, réouverture, date) ;
- `markets` : les taux, la volatilité, la liquidité et les positions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline

from tresor import features as ft
from tresor import models as md

TARGET = "btc"
PARTS = ("past_results", "size_calendar", "markets")
_PART_OF_GROUP = {"history": "past_results", "auction": "size_calendar"}  # le reste : markets
COLUMNS = ["cusip", "auction_date", "usual", *PARTS, "forecast"]
DRIVERS_FILE = "forecast_drivers.parquet"


def part_of(feature: str) -> str:
    return _PART_OF_GROUP.get(ft._group_of(feature), "markets")


def contributions(model: Pipeline, x: np.ndarray) -> np.ndarray:
    """Contributions additives de chaque variable (à une constante près), une ligne par enchère."""
    prepared, estimator = model[:-1].transform(x), model[-1]
    if isinstance(estimator, LGBMRegressor):
        return np.asarray(estimator.predict(prepared, pred_contrib=True))[:, :-1]
    if isinstance(estimator, RandomForestRegressor):
        import shap  # import local : la bibliothèque est lente à charger

        return np.asarray(shap.TreeExplainer(estimator).shap_values(prepared))
    return prepared * estimator.coef_


def explain(
    rows: pd.DataFrame, features: pd.DataFrame, models: dict[tuple[str, str, str], Pipeline]
) -> pd.DataFrame:
    """Une ligne par enchère à venir : niveau habituel, trois effets, prévision."""
    names = list(md.FEATURE_SETS["toutes"])
    parts = np.array([part_of(name) for name in names])
    done = features[features["status"].eq("completed") & features[TARGET].notna()]
    done = done.sort_values("auction_date", kind="stable")
    lines = []
    for row in rows.to_dict("records"):
        usual = row[f"{TARGET}_mean3"]
        same = done["family"].eq(row["family"]) & done["maturity_bucket"].eq(row["maturity_bucket"])
        last3 = done[same & (done["auction_date"] < row["auction_date"])].tail(3)
        if len(last3) < 3 or pd.isna(usual):
            continue
        x = np.vstack([[[row[n] for n in names]], last3[names]]).astype(float)
        change, forecast = np.zeros(len(names)), 0.0
        for name in md.MODEL_NAMES:
            model = models[(row["family"], TARGET, name)]
            values = contributions(model, x)
            change += (values[0] - values[1:].mean(axis=0)) / len(md.MODEL_NAMES)
            forecast += float(model.predict(x[:1])[0]) / len(md.MODEL_NAMES)
        effects = {part: float(change[parts == part].sum()) for part in PARTS}
        # Ce que les modèles attendaient aux 3 dernières enchères, face au niveau habituel.
        effects["past_results"] = forecast - usual - effects["size_calendar"] - effects["markets"]
        lines.append(
            {"cusip": row["cusip"], "auction_date": row["auction_date"], "usual": usual,
             **effects, "forecast": forecast}
        )  # fmt: skip
    return pd.DataFrame(lines, columns=COLUMNS)
