"""Fourchettes de prévision du bid-to-cover, par la méthode conforme (« split conformal »).

Idée : si, sur les dernières années, le modèle s'est trompé de moins de 0,12 dans 80 % des cas
pour le 10 ans, la fourchette d'une nouvelle enchère de 10 ans est la prévision ± 0,12. La
méthode ne suppose rien sur la forme des erreurs ; elle garantit la couverture si les erreurs à
venir ressemblent aux erreurs passées, ce que le backtest vérifie ici trimestre par trimestre.

Règles, pour rester dans le cadre « point-in-time » du projet :
- erreurs de la moyenne des 5 modèles, hors échantillon (backtest) ;
- pour une enchère, seules comptent les erreurs d'enchères antérieures au début de son
  trimestre de test, sur une fenêtre glissante de 3 ans (le niveau d'incertitude change) ;
- une fourchette par famille et maturité ; une maturité avec trop peu d'erreurs prend la
  fourchette de toute sa famille.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from tresor import models as md

LEVEL = 0.8  # part des résultats visée dans la fourchette
WINDOW_YEARS = 3
MIN_ERRORS = 20  # en dessous, la maturité prend la fourchette de sa famille
KEYS = ["family", "maturity_bucket"]


def errors(backtest: pd.DataFrame, model: str = md.ENSEMBLE) -> pd.DataFrame:
    """Erreurs absolues hors échantillon du bid-to-cover, une ligne par enchère."""
    data = backtest[
        (backtest["model"] == model)
        & (backtest["target"] == "btc")
        & (backtest["feature_set"] == "toutes")
    ].dropna(subset=["actual", "prediction"])
    data = data.assign(error=(data["actual"] - data["prediction"]).abs())
    columns = [*KEYS, "fold", "cusip", "auction_date", "actual", "prediction", "mean3", "error"]
    return data[columns].sort_values("auction_date", ignore_index=True)


def conformal_quantile(values: np.ndarray | pd.Series, level: float = LEVEL) -> float:
    """Quantile conforme : la ⌈(n + 1) × niveau⌉-ième plus petite erreur (correction pour un
    petit nombre d'erreurs). Infini si n est trop petit pour le niveau demandé."""
    ordered = np.sort(np.asarray(values, dtype=float))
    rank = math.ceil((len(ordered) + 1) * level)
    if len(ordered) == 0 or rank > len(ordered):
        return math.inf
    return float(ordered[rank - 1])


def half_widths(
    past: pd.DataFrame,
    before: pd.Timestamp,
    level: float = LEVEL,
    window_years: int = WINDOW_YEARS,
    min_errors: int = MIN_ERRORS,
) -> pd.DataFrame:
    """Demi-largeur de la fourchette par famille et maturité, à partir des erreurs des enchères
    tenues dans les `window_years` ans avant `before` (exclu)."""
    start = before - pd.DateOffset(years=window_years)
    window = past[(past["auction_date"] < before) & (past["auction_date"] >= start)]
    family_width = {
        family: conformal_quantile(part["error"], level)
        for family, part in window.groupby("family")
    }
    rows = []
    for (family, bucket), part in window.groupby(KEYS):
        pooled = len(part) < min_errors
        width = family_width[family] if pooled else conformal_quantile(part["error"], level)
        rows.append({"family": family, "maturity_bucket": bucket, "half_width": width,
                     "errors": len(part), "pooled": pooled})  # fmt: skip
    for family, width in family_width.items():  # maturité sans aucune erreur : la famille
        count = int((window["family"] == family).sum())
        rows.append({"family": family, "maturity_bucket": None, "half_width": width,
                     "errors": count, "pooled": True})  # fmt: skip
    return pd.DataFrame(rows, columns=[*KEYS, "half_width", "errors", "pooled"])


def attach(frame: pd.DataFrame, widths: pd.DataFrame, prediction: str) -> pd.DataFrame:
    """Ajoute `low` et `high` à chaque ligne de `frame` (colonnes family, maturity_bucket) autour
    de la colonne `prediction` ; une maturité inconnue prend la largeur de sa famille."""
    by_bucket = widths.dropna(subset=["maturity_bucket"]).set_index(KEYS)["half_width"]
    by_family = widths[widths["maturity_bucket"].isna()].set_index("family")["half_width"]
    keys = list(zip(frame["family"], frame["maturity_bucket"], strict=True))
    width = pd.Series(
        [by_bucket.get(key, by_family.get(key[0], np.nan)) for key in keys],
        index=frame.index,
        dtype=float,
    )
    width = width.replace(math.inf, np.nan)
    return frame.assign(low=frame[prediction] - width, high=frame[prediction] + width)


def backtest_ranges(backtest: pd.DataFrame, level: float = LEVEL) -> pd.DataFrame:
    """Fourchette de chaque enchère du backtest, calculée comme en direct : avec les seules
    erreurs connues au début de son trimestre de test. Les enchères sans assez d'historique
    (début du backtest) n'ont pas de fourchette."""
    past = errors(backtest)
    parts = []
    for fold, part in past.groupby("fold", sort=True):
        widths = half_widths(past, pd.Timestamp(fold), level)
        if widths.empty:
            continue
        parts.append(attach(part, widths, "prediction"))
    if not parts:
        return pd.DataFrame(columns=[*past.columns, "low", "high", "inside"])
    ranges = pd.concat(parts, ignore_index=True).dropna(subset=["low", "high"])
    return ranges.assign(
        inside=(ranges["actual"] >= ranges["low"]) & (ranges["actual"] <= ranges["high"])
    )


def coverage(ranges: pd.DataFrame, by: str | list[str] = "family") -> pd.DataFrame:
    """Part des résultats tombés dans la fourchette, et largeur moyenne de celle-ci."""
    return (
        ranges.assign(width=ranges["high"] - ranges["low"])
        .groupby(by)
        .agg(auctions=("inside", "size"), coverage=("inside", "mean"), width=("width", "mean"))
        .reset_index()
    )


def current_widths(
    backtest: pd.DataFrame, today: pd.Timestamp, level: float = LEVEL
) -> pd.DataFrame:
    """Largeurs à utiliser pour les enchères à venir : erreurs des 3 dernières années du
    backtest avant aujourd'hui."""
    return half_widths(errors(backtest), today, level)


# --- Chances d'une demande sous le niveau habituel ----------------------------------------------


def _signed_errors(past: pd.DataFrame, before: pd.Timestamp) -> pd.DataFrame:
    """Écarts réel − prévu des enchères tenues dans les 3 ans avant `before` (exclu)."""
    start = before - pd.DateOffset(years=WINDOW_YEARS)
    window = past[(past["auction_date"] < before) & (past["auction_date"] >= start)]
    return window.assign(signed=window["actual"] - window["prediction"])


def chance_below(
    frame: pd.DataFrame, past: pd.DataFrame, before: pd.Timestamp, prediction: str, usual: str
) -> pd.Series:
    """Probabilité que le bid-to-cover tombe sous le niveau habituel (`usual`), par enchère.

    Part des erreurs passées de la maturité (3 ans ; la famille si elles sont trop peu) qui, si
    elles se répétaient, mettraient le résultat sous ce niveau. Chaque erreur compte dans les
    deux sens, comme pour la fourchette : la chance penche donc toujours du côté de la
    prévision, au lieu d'être annulée par le hasard de quelques dizaines d'erreurs tombées du
    même côté (cas du 52 semaines en décembre 2026). Le « + 1, + 2 » évite 0 et 100 %.
    """
    window = _signed_errors(past, before)
    by_family = {key: part["signed"].to_numpy() for key, part in window.groupby("family")}
    by_bucket = {key: part["signed"].to_numpy() for key, part in window.groupby(KEYS)}
    values = []
    columns = [frame["family"], frame["maturity_bucket"], frame[prediction], frame[usual]]
    for family, bucket, forecast, level in zip(*columns, strict=True):
        known = by_bucket.get((family, bucket), np.array([]))
        if len(known) < MIN_ERRORS:
            known = by_family.get(family, np.array([]))
        if len(known) < MIN_ERRORS or pd.isna(forecast) or pd.isna(level):
            values.append(np.nan)
        else:
            both = np.concatenate([known, -known])
            gap = level - forecast
            below = (both < gap).sum() + (both == gap).sum() / 2  # à égalité : une demi-voix
            values.append(float(below + 1) / (len(both) + 2))
    return pd.Series(values, index=frame.index, dtype=float)


def backtest_chances(backtest: pd.DataFrame) -> pd.DataFrame:
    """La même probabilité pour chaque enchère du backtest, avec les seules erreurs connues au
    début de son trimestre, et ce qui s'est passé (`below`)."""
    past = errors(backtest).dropna(subset=["mean3"])
    parts = [
        part.assign(chance=chance_below(part, past, pd.Timestamp(fold), "prediction", "mean3"))
        for fold, part in past.groupby("fold", sort=True)
    ]
    chances = pd.concat(parts, ignore_index=True).dropna(subset=["chance"])
    return chances.assign(below=chances["actual"] < chances["mean3"])
