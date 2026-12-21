"""Une deuxième règle simple à battre, et la correction des prévisions trop ambitieuses.

- `weighted_rule` : moyenne de toutes les enchères passées de la maturité, où les récentes
  comptent plus (poids divisé par deux toutes les `demi_vie` enchères). Elle est plus dure à
  battre que mean3. La demi-vie est choisie sur 2014-2019, le modèle est jugé sur 2020-2026.
- `corrections` : une mesure dont la prévision ne bat pas mean3 sur 2014-2019 est ramenée vers
  mean3, d'un poids appris sur les seules erreurs hors échantillon déjà connues.

Rien n'est ré-entraîné : tout part des prévisions du backtest (quelques secondes).
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from tresor import models as md
from tresor.config import CLEAN_DIR, OUTPUT_DIR, RANDOM_STATE

logger = logging.getLogger(__name__)

HALF_LIVES = (1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 9.0, 13.0)  # en nombre d'enchères
MIN_YEARS = 2  # années d'erreurs passées avant de corriger dans le backtest
RULE_FILE = "weighted_rule.csv"
CORRECTIONS_FILE = "corrections.csv"
_SELECTION_END = md.PERIODS[md.SELECTION_PERIOD][1]


def reference_forecasts(backtest: pd.DataFrame) -> pd.DataFrame:
    """Prévisions du modèle du site (moyenne des 5, toutes variables) avec cible et mean3 connus."""
    rows = backtest[(backtest["model"] == md.ENSEMBLE) & (backtest["feature_set"] == "toutes")]
    return rows.dropna(subset=["actual", "prediction", "mean3"])


def weighted_history(auctions: pd.DataFrame, half_life: float, value: str = "btc") -> pd.Series:
    """Moyenne pondérée des enchères passées de la même série, sans jamais l'enchère du jour."""
    return auctions.groupby("series_key")[value].transform(
        lambda past: past.shift().ewm(halflife=half_life).mean()
    )


def _squared(frame: pd.DataFrame, column: str) -> pd.Series:
    return (frame["actual"] - frame[column]) ** 2


def r2_against(frame: pd.DataFrame, reference: str, column: str = "prediction") -> float:
    """1 − erreurs au carré de `column` / erreurs au carré de `reference`."""
    return float(1 - _squared(frame, column).sum() / _squared(frame, reference).sum())


def r2_interval(
    frame: pd.DataFrame, reference: str, column: str = "prediction", draws: int = md.BOOTSTRAP_DRAWS
) -> tuple[float, float]:
    """Intervalle à 90 % de ce R², par bootstrap d'années entières (comme dans models)."""
    year = frame["auction_date"].dt.year
    model = _squared(frame, column).groupby(year).sum().to_numpy()
    rule = _squared(frame, reference).groupby(year).sum().to_numpy()
    draw = np.random.default_rng(RANDOM_STATE).integers(0, len(model), size=(draws, len(model)))
    values = 1 - model[draw].sum(axis=1) / rule[draw].sum(axis=1)
    low, high = np.quantile(values, [0.05, 0.95])
    return float(low), float(high)


def weighted_rule(backtest: pd.DataFrame, auctions: pd.DataFrame) -> pd.DataFrame:
    """Le modèle face à la moyenne pondérée, pour le bid-to-cover de chaque famille."""
    history = auctions[auctions["status"].eq("completed") & auctions["series_key"].notna()]
    history = history.sort_values("auction_date", kind="stable")
    names = {half_life: f"rule_{half_life}" for half_life in HALF_LIVES}
    history = history.assign(**{n: weighted_history(history, h) for h, n in names.items()})
    keys = ["cusip", "auction_date"]
    data = reference_forecasts(backtest)
    data = data[data["target"] == "btc"].merge(history[[*keys, *names.values()]], on=keys)
    data = data.dropna(subset=list(names.values()))
    rows = []
    for family, part in data.groupby("family"):
        chosen_on = part[part["auction_date"] <= _SELECTION_END]
        judged_on = part[part["auction_date"] > _SELECTION_END]
        half_life = min(HALF_LIVES, key=lambda h: _squared(chosen_on, names[h]).sum())
        rule = names[half_life]
        low, high = r2_interval(judged_on, rule)
        rows.append(
            {
                "family": family,
                "half_life": half_life,
                "n": len(judged_on),
                "model_vs_mean3": r2_against(judged_on, "mean3"),
                "rule_vs_mean3": r2_against(judged_on, "mean3", rule),
                "model_vs_rule": r2_against(judged_on, rule),
                "ci_low": low,
                "ci_high": high,
            }
        )
    return pd.DataFrame(rows)


# --- Correction : ramener vers mean3 une prévision qui ne la bat pas -------------------------


def shrink_weight(past: pd.DataFrame) -> float:
    """Part de l'écart prévu à garder, entre 0 (mean3) et 1 (prévision telle quelle) : moindres
    carrés de l'écart réalisé sur l'écart prévu."""
    predicted = past["prediction"] - past["mean3"]
    actual = past["actual"] - past["mean3"]
    total = float((predicted**2).sum())
    return float(np.clip((predicted * actual).sum() / total, 0, 1)) if total > 0 else 0.0


def shrink(prediction: np.ndarray, mean3: np.ndarray, weight: float) -> np.ndarray:
    """Prévision ramenée vers mean3 ; sans mean3 connu, elle reste telle quelle."""
    prediction, mean3 = np.asarray(prediction, dtype=float), np.asarray(mean3, dtype=float)
    return np.where(np.isnan(mean3), prediction, mean3 + weight * (prediction - mean3))


def corrected_walk_forward(part: pd.DataFrame) -> pd.DataFrame:
    """Prévision corrigée année par année : le poids vient des seules années d'avant."""
    year = part["auction_date"].dt.year
    kept = []
    for current in sorted(year.unique())[MIN_YEARS:]:
        weight = shrink_weight(part[year < current])
        test = part[year == current]
        kept.append(test.assign(corrected=shrink(test["prediction"], test["mean3"], weight)))
    return pd.concat(kept, ignore_index=True)


def corrections(backtest: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par famille et mesure : correction appliquée ou non, poids actuel, effet.

    La décision se lit sur 2014-2019 seulement (R² contre mean3 négatif ou nul), l'effet sur
    2020-2026. Le poids actuel, pour les prévisions du soir, utilise toutes les erreurs connues.
    """
    rows = []
    for (family, target), part in reference_forecasts(backtest).groupby(["family", "target"]):
        before = r2_against(part[part["auction_date"] <= _SELECTION_END], "mean3")
        judged = corrected_walk_forward(part)
        judged = judged[judged["auction_date"] > _SELECTION_END]
        low, high = r2_interval(judged, "mean3", "corrected")
        rows.append(
            {
                "family": family,
                "target": target,
                "r2_selection": before,
                "applied": before <= 0,
                "weight": shrink_weight(part),
                "r2_raw": r2_against(judged, "mean3"),
                "r2_corrected": r2_against(judged, "mean3", "corrected"),
                "ci_low": low,
                "ci_high": high,
            }
        )
    return pd.DataFrame(rows)


def applied_weights(output_dir: Path = OUTPUT_DIR) -> dict[tuple[str, str], float]:
    """Poids des corrections en service, par (famille, mesure) ; vide si le fichier manque."""
    path = output_dir / CORRECTIONS_FILE
    if not path.exists():
        return {}
    table = pd.read_csv(path)
    used = table[table["applied"].astype(bool)]
    return {(row.family, row.target): float(row.weight) for row in used.itertuples()}


def run_rules(clean_dir: Path = CLEAN_DIR, output_dir: Path = OUTPUT_DIR) -> None:
    """Écrit les deux tableaux à partir du backtest déjà calculé."""
    backtest = pd.read_parquet(output_dir / "backtest_predictions.parquet")
    auctions = pd.read_parquet(clean_dir / "auctions.parquet")
    weighted_rule(backtest, auctions).to_csv(output_dir / RULE_FILE, index=False)
    corrections(backtest).to_csv(output_dir / CORRECTIONS_FILE, index=False)
    logger.info("Règle pondérée et corrections écrites dans %s", output_dir)
