"""Tri rapide de variables candidates (décembre 2026) : `python -m tresor.pipeline --screen`.

Le test complet à 5 modèles prend environ une heure par cible, surtout à cause de LightGBM et de
la forêt aléatoire. Pour trier beaucoup d'idées, on procède en deux temps :

1. **Tri** : le même walk-forward (trimestres depuis 2014, mêmes enchères), avec seulement les
   3 modèles linéaires (Ridge, Lasso, ElasticNet) et leur moyenne, une centaine de fois plus
   rapides. Chaque groupe de tresor.features.SCREEN_GROUPS est ajouté aux variables du site,
   et un **groupe placebo** (3 colonnes de bruit pur) donne le gain qu'on obtient par hasard en
   ajoutant des colonnes. Un groupe survit si son gain est positif, dépasse celui du placebo,
   et que le test par inversion des signes donne p < 0,25 (seuil large : le tri ne doit pas
   écarter une bonne idée).
2. **Confirmation** : les survivants seuls passent le test complet à 5 modèles. La correction de
   Holm porte sur toutes les comparaisons du tri, pas seulement sur les survivants, car tri et
   confirmation utilisent les mêmes années.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from tresor import features as ft
from tresor import models as md
from tresor import new_data as nd
from tresor.config import CLEAN_DIR, OUTPUT_DIR, RANDOM_STATE

logger = logging.getLogger(__name__)

BASE = "toutes"
PLACEBO = "placebo"
PLACEBO_COLUMNS = ("placebo_1", "placebo_2", "placebo_3")
LINEAR_MODELS = ("ridge", "lasso", "elasticnet")
LINEAR_AVERAGE = "moyenne_lineaire"
PERIOD = "2014-2026"
MAX_P = 0.25  # seuil du tri : large, une idée écartée ici ne revient pas
SCREEN_FILE = "feature_screen.csv"
CONFIRM_FILE = "feature_confirm.csv"

FEATURE_SETS: dict[str, tuple[str, ...]] = {
    BASE: md.FEATURE_SETS[BASE],
    **{
        f"{BASE}+{group}": (*md.FEATURE_SETS[BASE], *names)
        for group, names in ft.SCREEN_GROUPS.items()
    },  # fmt: skip
    f"{BASE}+{PLACEBO}": (*md.FEATURE_SETS[BASE], *PLACEBO_COLUMNS),
}


def with_placebo(sample: pd.DataFrame) -> pd.DataFrame:
    """Ajoute 3 colonnes de bruit pur, toujours les mêmes (graine fixe) : connues à tout moment,
    elles ne peuvent rien prévoir."""
    rng = np.random.default_rng(RANDOM_STATE)
    noise = rng.standard_normal((len(sample), len(PLACEBO_COLUMNS)))
    return sample.assign(**{name: noise[:, i] for i, name in enumerate(PLACEBO_COLUMNS)})


def add_average(predictions: pd.DataFrame, members: Sequence[str], name: str) -> pd.DataFrame:
    """Moyenne des prévisions de `members`, enchère par enchère, sous le nom `name`."""
    keys = ["family", "target", "feature_set", "fold", "cusip", "auction_date"]
    part = predictions[predictions["model"].isin(members)]
    first = part.groupby(keys, sort=False).first().reset_index()
    mean = part.groupby(keys, sort=False)["prediction"].mean().reset_index()
    average = first.drop(columns="prediction").merge(mean, on=keys).assign(model=name)
    return pd.concat([predictions, average[predictions.columns]], ignore_index=True)


def gains_table(predictions: pd.DataFrame, model: str, period: str = PERIOD) -> pd.DataFrame:
    """Gain de chaque jeu sur la base : R², intervalle, années de gain, inversion des signes."""
    rows = []
    data = md.in_period(predictions[predictions["model"] == model], period)
    for (family, target), part in data.groupby(["family", "target"]):
        base = part[part["feature_set"] == BASE]
        base_r2 = md.score(base)["r2_vs_mean3"]
        for feature_set, candidate in part.groupby("feature_set", sort=False):
            if feature_set == BASE:
                continue
            gains = nd.yearly_gains(base, candidate)
            low, high = md.bootstrap_r2(candidate, other=base)
            rows.append(
                {
                    "period": period,
                    "family": family,
                    "target": target,
                    "model": model,
                    "group": feature_set.removeprefix(f"{BASE}+"),
                    "r2_base": base_r2,
                    "gain": md.score(candidate)["r2_vs_mean3"] - base_r2,
                    "gain_ci_low": low,
                    "gain_ci_high": high,
                    "years_positive": int((gains > 0).sum()),
                    "years": len(gains),
                    "p_sign_flip": nd.sign_flip_p(gains),
                }
            )
    return pd.DataFrame(rows)


def screen_verdicts(table: pd.DataFrame) -> pd.DataFrame:
    """Survivant : gain positif, au-dessus du placebo de la même famille et cible, p < 0,25."""
    placebo = table[table["group"] == PLACEBO].set_index(["family", "target"])["gain"]
    table = table.copy()
    table["placebo_gain"] = [placebo.get((f, t), np.nan) for f, t in zip(
        table["family"], table["target"], strict=True)]  # fmt: skip
    table["survives"] = (
        (table["group"] != PLACEBO)
        & (table["gain"] > 0)
        & (table["gain"] > table["placebo_gain"])
        & (table["p_sign_flip"] < MAX_P)
    )
    return table


def holm_over_screen(p_values: pd.Series, screened: int) -> pd.Series:
    """Holm sur toutes les comparaisons du tri : celles écartées au tri comptent pour p = 1
    (elles n'ont pas été confirmées, mais elles ont été regardées)."""
    padding = pd.Series(1.0, index=[f"_écartée_{i}" for i in range(screened - len(p_values))])
    return nd.holm(pd.concat([p_values, padding])).loc[p_values.index]


def _write(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
    frame.to_csv(temporary_path, index=False)
    temporary_path.replace(path)


def run_screen(
    clean_dir: Path = CLEAN_DIR,
    output_dir: Path = OUTPUT_DIR,
    targets: Sequence[str] = ft.TARGETS,
    groups: Sequence[str] | None = None,
    n_jobs: int = -1,
) -> pd.DataFrame:
    """Étape 1 : tri rapide des groupes (tous par défaut), sur les 4 cibles et les 2 familles.

    Avec `groups`, seuls ces groupes sont recalculés (avec la base et le placebo) ; les lignes
    déjà enregistrées pour les autres groupes sont gardées.
    """
    groups = list(ft.SCREEN_GROUPS) if groups is None else list(groups)
    sets = [BASE, *(f"{BASE}+{group}" for group in groups), f"{BASE}+{PLACEBO}"]
    sample = with_placebo(ft.model_sample(pd.read_parquet(clean_dir / "features.parquet")))
    tasks = [
        md.Task(family, target, model, feature_set)
        for family in ft.MODELED_FAMILIES
        for target in targets
        for model in LINEAR_MODELS
        for feature_set in sets
    ]
    predictions = md.run_walk_forward(sample, tasks, n_jobs=n_jobs, feature_sets=FEATURE_SETS)
    predictions = md.add_constant_benchmark(predictions, sample)  # exigé par md.score
    predictions = add_average(predictions, LINEAR_MODELS, LINEAR_AVERAGE)
    table = gains_table(predictions, LINEAR_AVERAGE)
    previous_path = output_dir / SCREEN_FILE
    if previous_path.exists():
        previous = pd.read_csv(previous_path)
        kept = previous[~previous["group"].isin([*groups, PLACEBO])]
        table = pd.concat([kept[table.columns], table], ignore_index=True)
    table = screen_verdicts(table)
    _write(table, output_dir / SCREEN_FILE)
    logger.info(
        "Tri rapide (moyenne des 3 modèles linéaires, %s) :\n%s",
        PERIOD,
        table.sort_values("p_sign_flip")[
            ["family", "target", "group", "gain", "placebo_gain", "years_positive",
             "p_sign_flip", "survives"]
        ].round(4).to_string(index=False),
    )  # fmt: skip
    return table


def run_confirm(
    clean_dir: Path = CLEAN_DIR,
    output_dir: Path = OUTPUT_DIR,
    groups: Sequence[str] | None = None,
    n_jobs: int = -1,
) -> pd.DataFrame:
    """Étape 2 : les survivants du tri passent le test complet à 5 modèles (et leur moyenne).

    Avec `groups`, seuls les survivants de ces groupes sont calculés ; les confirmations déjà
    enregistrées pour les autres sont gardées. La correction de Holm compte toutes les
    comparaisons du tri (groupes × familles × cibles), recalculée sur l'ensemble.
    """
    screened = pd.read_csv(output_dir / SCREEN_FILE)
    tested = screened[screened["group"] != PLACEBO]
    survivors = tested[tested["survives"]]
    if groups is not None:
        survivors = survivors[survivors["group"].isin(groups)]
    previous_path = output_dir / CONFIRM_FILE
    if survivors.empty and groups is not None and previous_path.exists():
        # Rien de neuf à confirmer, mais le tri compte plus de comparaisons : Holm est recalculé
        # sur les confirmations déjà enregistrées.
        logger.info("Aucun survivant dans %s : Holm recalculé sur %d comparaisons.",
                    list(groups), len(tested))  # fmt: skip
        table = pd.read_csv(previous_path)
        table["p_holm"] = holm_over_screen(table["p_sign_flip"], len(tested))
        table["screened_comparisons"] = len(tested)
        _write(table, previous_path)
        return table
    if survivors.empty:
        logger.info("Aucun survivant au tri : rien à confirmer.")
        table = pd.DataFrame()
        _write(table, output_dir / CONFIRM_FILE)
        return table
    sample = ft.model_sample(pd.read_parquet(clean_dir / "features.parquet"))
    tasks = []
    for row in survivors.itertuples():
        for model in md.MODEL_NAMES:
            for feature_set in (BASE, f"{BASE}+{row.group}"):
                tasks.append(md.Task(row.family, row.target, model, feature_set))
    tasks = list(dict.fromkeys(tasks))  # la base est partagée entre survivants
    predictions = md.run_walk_forward(sample, tasks, n_jobs=n_jobs, feature_sets=FEATURE_SETS)
    predictions = md.add_constant_benchmark(predictions, sample)
    predictions = add_average(predictions, md.MODEL_NAMES, md.ENSEMBLE)
    table = gains_table(predictions, md.ENSEMBLE)
    wanted = set(zip(survivors["family"], survivors["target"], survivors["group"], strict=True))
    table = table[[
        (f, t, g) in wanted for f, t, g in zip(table["family"], table["target"], table["group"],
                                                strict=True)
    ]].copy()  # fmt: skip
    if groups is not None and previous_path.exists():
        try:
            previous = pd.read_csv(previous_path)
        except pd.errors.EmptyDataError:
            previous = pd.DataFrame(columns=table.columns)
        kept = previous[~previous["group"].isin(groups)]
        table = pd.concat([kept[[c for c in table.columns if c in kept]], table],
                          ignore_index=True)  # fmt: skip
    count = len(tested)
    table["p_holm"] = holm_over_screen(table["p_sign_flip"], count)
    table["screened_comparisons"] = count
    _write(table, output_dir / CONFIRM_FILE)
    logger.info("Confirmation (moyenne des 5) :\n%s", table.round(4).to_string(index=False))
    return table
