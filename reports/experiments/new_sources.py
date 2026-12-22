"""Trois sources gratuites de plus, testées comme les autres idées du projet (22 décembre 2026).

- **Portage contre le taux au jour le jour** : taux de la maturité moins l'EFFR (FRED, publié le
  jour ouvré suivant), et sa variation sur 20 séances. Un titre qui rapporte plus que le
  placement au jour le jour devrait attirer plus d'acheteurs.
- **Titres de la Fed arrivant à échéance** : avoirs du SOMA dans les titres remboursés, annoncés
  avec l'enchère (Fiscal Data, champ ``soma_holdings``), rapportés au montant offert. La Fed les
  réinvestit en achetant à l'enchère, en plus de l'offre au public.
- **Fonds monétaires** : encours total et part placée en titres du Trésor (OFR, données N-MFP de
  la SEC, mensuelles depuis fin 2010). Avant juin 2024, ces données n'étaient publiques que 60
  jours après la fin du mois : on compte 70 jours de délai sur tout l'historique, par prudence.

Méthode et règle, fixées avant le résultat : celles de ``tresor.screen``. Tri avec la moyenne des
3 modèles linéaires (gain > 0, au-dessus du placebo, p < 0,25), puis confirmation des survivants
avec les 5 modèles. Une idée n'entre dans le modèle du site que si la probabilité corrigée de
Holm est sous 0,05, la correction comptant toutes les comparaisons du projet (80 déjà faites,
plus les 24 d'ici).

Les données sources sont gardées dans ``data/output/experiments/`` : le script se relance sans
réseau. ``--download`` les retélécharge (l'EFFR demande la clé FRED de ``.env``).

    python reports/experiments/new_sources.py            # tri (5 min) puis confirmation (30 min)
    python reports/experiments/new_sources.py --download
"""

from __future__ import annotations

import argparse
import json

import httpx
import numpy as np
import pandas as pd

from tresor import features as ft
from tresor import models as md
from tresor import screen as sc
from tresor.config import CLEAN_DIR, OUTPUT_DIR, RAW_DIR

FOLDER = OUTPUT_DIR / "experiments"
EFFR_FILE = FOLDER / "fred_effr.parquet"
OFR_FILE = FOLDER / "ofr_money_funds.parquet"
OFR_SERIES = {"total": "MMF-MMF_TOT-M", "treasury": "MMF-MMF_T_TOT-M"}
OFR_URL = "https://data.financialresearch.gov/v1/series/timeseries"
OFR_DELAY = pd.Timedelta(days=70)
SCREEN_FILE = FOLDER / "new_sources_screen.csv"
CONFIRM_FILE = FOLDER / "new_sources_confirm.csv"
PREVIOUS_COMPARISONS = 80  # tri de décembre 2026 (tresor.screen), déjà regardé
GROUPS = {
    "overnight_carry": ("carry_vs_effr", "carry_chg_20d"),
    "fed_rollover": ("fed_rollover_share",),
    "money_funds": ("mmf_assets_chg_3m", "mmf_treasury_share"),
}
BASE = sc.BASE
SETS = {
    BASE: md.FEATURE_SETS[BASE],
    **{f"{BASE}+{group}": (*md.FEATURE_SETS[BASE], *names) for group, names in GROUPS.items()},
    f"{BASE}+{sc.PLACEBO}": (*md.FEATURE_SETS[BASE], *sc.PLACEBO_COLUMNS),
}


def download() -> None:
    """Télécharge l'EFFR (FRED, avec ses dates de publication) et les fonds monétaires (OFR)."""
    from tresor.config import get_fred_api_key
    from tresor.http import build_client
    from tresor.sources import fred

    FOLDER.mkdir(parents=True, exist_ok=True)
    series = fred.FredSeries("EFFR", "taux au jour le jour", fred.next_business_day)
    with build_client() as client:
        fred.fetch_series(client, series, get_fred_api_key()).to_parquet(EFFR_FILE, index=False)
    frames = []
    for name, mnemonic in OFR_SERIES.items():
        response = httpx.get(OFR_URL, params={"mnemonic": mnemonic}, timeout=60)
        response.raise_for_status()
        frame = pd.DataFrame(response.json(), columns=["date", "value"]).assign(series=name)
        frames.append(frame)
    pd.concat(frames, ignore_index=True).to_parquet(OFR_FILE, index=False)


def known_before(dates: pd.Series, available: pd.Series, values: np.ndarray) -> np.ndarray:
    """Dernière valeur publiée strictement avant chaque date (rien de futur)."""
    right = pd.DataFrame({"seen": pd.to_datetime(available), "value": values})
    right = right.dropna().sort_values("seen")
    left = pd.DataFrame({"date": pd.to_datetime(dates).to_numpy(), "row": np.arange(len(dates))})
    merged = pd.merge_asof(
        left.sort_values("date"), right, left_on="date", right_on="seen",
        allow_exact_matches=False,
    )  # fmt: skip
    return merged.sort_values("row")["value"].to_numpy()


def build_features(features: pd.DataFrame) -> pd.DataFrame:
    """Ajoute les 5 variables testées aux variables du site."""
    effr = pd.read_parquet(EFFR_FILE)
    effr = effr[effr["value"] != "."]
    values, seen = effr["value"].astype(float).to_numpy(), effr["available_at"]
    now = known_before(features["auction_date"], seen, values)
    month_ago = known_before(features["auction_date"] - pd.Timedelta(days=28), seen, values)
    features = features.assign(
        carry_vs_effr=features["rate_level"] - now,
        carry_chg_20d=features["rate_chg_20d"] - (now - month_ago),
    )

    auctions = pd.read_parquet(RAW_DIR / "fiscaldata_auctions.parquet")
    number = lambda column: pd.to_numeric(auctions[column], errors="coerce")  # noqa: E731
    share = (
        (number("soma_holdings") / number("offering_amt"))
        .groupby([auctions["cusip"], pd.to_datetime(auctions["auction_date"])])
        .first()
        .rename("fed_rollover_share")
    )
    features = features.join(share, on=["cusip", "auction_date"])

    funds = pd.read_parquet(OFR_FILE).assign(date=lambda f: pd.to_datetime(f["date"]))
    funds = funds.pivot(index="date", columns="series", values="value").sort_index()
    seen = funds.index + OFR_DELAY
    growth = np.log(funds["total"] / funds["total"].shift(3)).to_numpy()
    return features.assign(
        mmf_assets_chg_3m=known_before(features["auction_date"], seen, growth),
        mmf_treasury_share=known_before(
            features["auction_date"], seen, (funds["treasury"] / funds["total"]).to_numpy()
        ),
    )


def run(n_jobs: int = 4) -> tuple[pd.DataFrame, pd.DataFrame]:
    sample = ft.model_sample(build_features(pd.read_parquet(CLEAN_DIR / "features.parquet")))
    sample = sc.with_placebo(sample)
    tasks = [
        md.Task(family, target, model, feature_set)
        for family in ft.MODELED_FAMILIES
        for target in ft.TARGETS
        for model in sc.LINEAR_MODELS
        for feature_set in SETS
    ]
    predictions = md.run_walk_forward(sample, tasks, n_jobs=n_jobs, feature_sets=SETS)
    predictions = sc.add_average(
        md.add_constant_benchmark(predictions, sample), sc.LINEAR_MODELS, sc.LINEAR_AVERAGE
    )
    screened = sc.screen_verdicts(sc.gains_table(predictions, sc.LINEAR_AVERAGE))
    FOLDER.mkdir(parents=True, exist_ok=True)
    screened.to_csv(SCREEN_FILE, index=False)
    confirmed = confirm(sample, screened, n_jobs)
    confirmed.to_csv(CONFIRM_FILE, index=False)
    return screened, confirmed


def confirm(sample: pd.DataFrame, screened: pd.DataFrame, n_jobs: int) -> pd.DataFrame:
    """Les survivants du tri passent le test à 5 modèles ; Holm sur toutes les comparaisons."""
    survivors = screened[screened["survives"]]
    tasks = list(
        dict.fromkeys(
            md.Task(row.family, row.target, model, feature_set)
            for row in survivors.itertuples()
            for model in ("lightgbm", "random_forest", "elasticnet", "lasso", "ridge")
            for feature_set in (BASE, f"{BASE}+{row.group}")
        )
    )
    predictions = md.run_walk_forward(sample, tasks, n_jobs=n_jobs, feature_sets=SETS)
    predictions = sc.add_average(
        md.add_constant_benchmark(predictions, sample), md.MODEL_NAMES, md.ENSEMBLE
    )
    table = sc.gains_table(predictions, md.ENSEMBLE).merge(
        survivors[["family", "target", "group"]], on=["family", "target", "group"]
    )
    tested = int((screened["group"] != sc.PLACEBO).sum())
    table["p_holm"] = sc.holm_over_screen(table["p_sign_flip"], PREVIOUS_COMPARISONS + tested)
    table["screened_comparisons"] = PREVIOUS_COMPARISONS + tested
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true", help="retélécharger les sources")
    parser.add_argument("--jobs", type=int, default=4, help="cœurs utilisés (défaut : 4)")
    args = parser.parse_args()
    if args.download or not (EFFR_FILE.exists() and OFR_FILE.exists()):
        download()
    screened, confirmed = run(args.jobs)
    print(json.dumps({"survivors": int(screened["survives"].sum())}))
    print(confirmed.round(4).to_string(index=False))
