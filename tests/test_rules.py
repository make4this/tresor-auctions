"""Règle pondérée, correction vers mean3, chances et explication des prévisions."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from tresor import app_data as ad
from tresor import drivers, rules
from tresor import intervals as iv
from tresor import models as md


def backtest_rows(years: range, slope: float, target: str = "dealer_share") -> pd.DataFrame:
    """L'écart réalisé vaut `slope` × l'écart prévu, sans bruit."""
    days = [pd.Timestamp(year, month, 5) for year in years for month in range(1, 13)]
    gap = np.where(np.arange(len(days)) % 2 == 0, 0.1, -0.1)
    return pd.DataFrame(
        {
            "family": "bill", "target": target, "model": md.ENSEMBLE, "feature_set": "toutes",
            "fold": [day.to_period("Q").start_time for day in days],
            "cusip": [f"C{i}" for i in range(len(days))], "auction_date": days,
            "maturity_bucket": "4W", "mean3": 2.5, "prediction": 2.5 + gap,
            "actual": 2.5 + slope * gap,
        }
    )  # fmt: skip


def test_the_weighted_history_never_sees_the_auction_itself() -> None:
    auctions = pd.DataFrame({"series_key": ["a"] * 3, "btc": [2.0, 3.0, 99.0]})

    past = rules.weighted_history(auctions, half_life=1.0)

    assert np.isnan(past[0]) and past[1] == 2.0
    assert past[2] == pytest.approx((2.0 * 0.5 + 3.0) / 1.5)  # la plus récente pèse le double


def test_only_a_measure_that_fails_on_the_selection_years_is_corrected() -> None:
    bad = backtest_rows(range(2014, 2023), slope=0.25)
    good = backtest_rows(range(2014, 2023), slope=1.0, target="btc")

    table = rules.corrections(pd.concat([bad, good])).set_index("target")

    assert table.loc["dealer_share", "applied"] and not table.loc["btc", "applied"]
    assert table.loc["dealer_share", "weight"] == pytest.approx(0.25)
    assert table.loc["dealer_share", "r2_raw"] < 0 < table.loc["dealer_share", "r2_corrected"]


def test_the_correction_only_learns_from_earlier_years() -> None:
    rows = backtest_rows(range(2014, 2018), slope=0.5)
    before = rules.corrected_walk_forward(rows)
    changed = rows.assign(actual=rows["actual"].where(rows["auction_date"].dt.year < 2017, 9.0))

    after = rules.corrected_walk_forward(changed)

    assert np.allclose(before["corrected"], after["corrected"])  # 2017 n'a rien appris de 2017


def test_shrinking_keeps_the_forecast_when_the_usual_level_is_unknown() -> None:
    result = rules.shrink(np.array([3.0, 3.0]), np.array([2.0, np.nan]), 0.25)

    assert result.tolist() == [2.25, 3.0]


def test_applied_weights_are_read_from_the_file(tmp_path) -> None:
    assert rules.applied_weights(tmp_path) == {}
    pd.DataFrame(
        {"family": ["bill"] * 2, "target": ["btc", "tail_bp"], "applied": [False, True],
         "weight": [0.9, 0.3]}
    ).to_csv(tmp_path / rules.CORRECTIONS_FILE, index=False)  # fmt: skip

    assert rules.applied_weights(tmp_path) == {("bill", "tail_bp"): 0.3}


def test_the_chance_counts_past_errors_and_never_says_never() -> None:
    days = pd.date_range("2024-01-01", periods=38, freq="7D")
    past = pd.DataFrame(
        {"family": "bill", "maturity_bucket": "4W", "auction_date": days, "prediction": 2.5,
         "actual": 2.5 + np.where(np.arange(38) < 19, -0.1, 0.1)}
    )  # fmt: skip
    asked = pd.DataFrame(
        {"family": "bill", "maturity_bucket": "4W", "pred": [2.5, 3.5], "usual": 2.5}
    )

    chance = iv.chance_below(asked, past, pd.Timestamp("2025-01-01"), "pred", "usual")

    assert chance.tolist() == [0.5, pytest.approx(1 / 78)]
    none_known = iv.chance_below(asked, past, days[0], "pred", "usual")
    assert none_known.isna().all()


def test_the_chance_always_leans_the_way_of_the_forecast() -> None:
    """Des erreurs passées presque toutes du même côté n'annulent pas la prévision."""
    days = pd.date_range("2024-01-01", periods=38, freq="7D")
    past = pd.DataFrame(
        {"family": "bill", "maturity_bucket": "52W", "auction_date": days, "prediction": 3.0,
         "actual": 3.0 + np.where(np.arange(38) >= 30, -0.2, np.linspace(0, 0.4, 38))}
    )  # fmt: skip
    asked = pd.DataFrame(
        {"family": "bill", "maturity_bucket": "52W", "pred": [3.0, 3.17, 3.085], "usual": 3.085}
    )

    chance = iv.chance_below(asked, past, pd.Timestamp("2025-01-01"), "pred", "usual")

    assert chance[0] > 0.6 and chance[1] == pytest.approx(1 - chance[0])  # même écart, miroir
    assert chance[2] == pytest.approx(0.5)


def test_a_maturity_with_few_small_errors_does_not_make_the_chance_too_sure() -> None:
    """Les erreurs de toute la famille comptent, pas seulement celles de la maturité."""
    days = pd.date_range("2024-01-01", periods=80, freq="7D")
    small = np.arange(80) % 2 == 0  # le 5 ans s'est peu trompé, le 10 ans beaucoup
    past = pd.DataFrame(
        {"family": "nominal_coupon", "maturity_bucket": np.where(small, "5Y", "10Y"),
         "auction_date": days, "prediction": 2.5, "actual": np.where(small, 2.51, 2.8)}
    )  # fmt: skip
    asked = pd.DataFrame(
        {"family": "nominal_coupon", "maturity_bucket": ["5Y"], "pred": 2.5, "usual": 2.4}
    )

    chance = iv.chance_below(asked, past, pd.Timestamp("2026-01-01"), "pred", "usual")

    assert chance[0] == pytest.approx(41 / 162)  # 5 ans seul : 1/82, soit « 10 sur 10 »


def test_chances_are_worded_on_the_likely_side() -> None:
    assert ad.chance_words(0.72) == (7, "7 in 10 chance of below-usual demand")
    assert ad.chance_words(0.28) == (7, "7 in 10 chance of above-usual demand")
    assert ad.chance_words(0.52)[0] == 5


def test_the_drivers_add_up_to_the_forecast() -> None:
    names = list(md.FEATURE_SETS["toutes"])
    rng = np.random.default_rng(0)
    features = pd.DataFrame(rng.normal(size=(60, len(names))), columns=names)
    features = features.assign(
        cusip=[f"C{i}" for i in range(60)], family="bill", maturity_bucket="4W",
        auction_date=pd.date_range("2024-01-01", periods=60), btc=rng.normal(2.5, 0.1, 60),
        status=["completed"] * 59 + ["upcoming"],
    )  # fmt: skip
    fitted = make_pipeline(StandardScaler(), Ridge()).fit(
        features[names].to_numpy()[:59], features["btc"][:59]
    )
    models = {("bill", "btc", name): fitted for name in md.MODEL_NAMES}

    row = drivers.explain(features.tail(1), features, models).iloc[0]

    assert row["forecast"] == pytest.approx(fitted.predict(features[names].to_numpy()[59:])[0])
    assert row["usual"] + row[list(drivers.PARTS)].sum() == pytest.approx(row["forecast"])
