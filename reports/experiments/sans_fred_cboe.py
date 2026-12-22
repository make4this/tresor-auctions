"""Le modèle du site a-t-il besoin des données FRED et Cboe ? (21 décembre 2026)

Walk-forward du site (mêmes 5 modèles, mêmes trimestres, mêmes enchères), avec toutes les
variables puis sans les 7 tirées de FRED (dollar, spread Baa, inflation anticipée, reverse
repo, bilan de la Fed) et du Cboe (VIX et sa variation). Compter 30 minutes sur 4 cœurs.

Règle fixée avant le résultat : « aussi bon » si, pour le bid-to-cover et la moyenne des 5, sur
2014-2026 et dans les deux familles, la borne basse à 90 % de l'écart de R² contre mean3
(sans − avec) reste au-dessus de −0,02, et si le modèle sans ces données garde un R² dont
l'intervalle à 90 % est entièrement positif.

    python reports/experiments/sans_fred_cboe.py
"""

from __future__ import annotations

import pandas as pd

from tresor import features as ft
from tresor import models as md
from tresor import new_data as nd
from tresor.config import CLEAN_DIR, OUTPUT_DIR

REMOVED = (
    "dollar_chg_20d", "credit_spread_baa", "breakeven_10y", "rrp_chg_4w_bn",
    "fed_assets_chg_13w", "vix", "vix_chg_5d",
)  # fmt: skip
FULL = md.FEATURE_SETS["toutes"]
SETS = {"toutes": FULL, "sans_fred_cboe": tuple(n for n in FULL if n not in REMOVED)}
RESULT = OUTPUT_DIR / "experiments" / "sans_fred_cboe.csv"


def compare(predictions: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par cible, période et famille : R² avec et sans, écart et intervalles."""
    rows = []
    ensemble = predictions[predictions["model"] == md.ENSEMBLE]
    for target, by_target in ensemble.groupby("target"):
        for period in md.PERIODS:
            for family, part in md.in_period(by_target, period).groupby("family"):
                full, light = (part[part["feature_set"] == name] for name in SETS)
                low, high = md.bootstrap_r2(light, other=full)
                light_low, light_high = md.bootstrap_r2(light)
                row = {
                    "target": target, "period": period, "family": family,
                    "n": md.score(light)["n"],
                    "r2_with": md.score(full)["r2_vs_mean3"],
                    "r2_without": md.score(light)["r2_vs_mean3"],
                    "gap_ci_low": low, "gap_ci_high": high,
                    "r2_without_ci_low": light_low, "r2_without_ci_high": light_high,
                    "direction_with": md.score(full)["direction"],
                    "direction_without": md.score(light)["direction"],
                }  # fmt: skip
                row["gap"] = row["r2_without"] - row["r2_with"]
                if target == "btc":
                    row["same_quality"] = low > -0.02 and light_low > 0
                    row["weak_calls_with"], row["weak_right_with"] = nd.weak_signal(full)
                    row["weak_calls_without"], row["weak_right_without"] = nd.weak_signal(light)
                rows.append(row)
    return pd.DataFrame(rows)


def main(n_jobs: int = 4) -> pd.DataFrame:
    sample = ft.model_sample(pd.read_parquet(CLEAN_DIR / "features.parquet"))
    tasks = [
        md.Task(family, target, model, feature_set)
        for target in ft.TARGETS
        for model in ("lightgbm", "random_forest", "elasticnet", "lasso", "ridge")
        for family in ft.MODELED_FAMILIES
        for feature_set in SETS
    ]  # les modèles lents d'abord : les cœurs restent occupés jusqu'au bout
    predictions = md.run_walk_forward(sample, tasks, n_jobs=n_jobs, feature_sets=SETS)
    predictions = md.add_ensemble(md.add_constant_benchmark(predictions, sample))
    table = compare(predictions)
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULT, index=False)
    return table


if __name__ == "__main__":
    print(main().round(4).to_string(index=False))
