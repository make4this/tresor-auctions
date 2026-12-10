"""Fourchettes de prévision : quantile conforme, fenêtre point-in-time, repli sur la famille."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from tresor import intervals as iv


def test_the_conformal_quantile_corrects_for_few_errors() -> None:
    errors = np.arange(1, 11) / 100  # 0,01 … 0,10
    assert iv.conformal_quantile(errors, 0.8) == pytest.approx(0.09)  # ⌈11 × 0,8⌉ = 9e
    assert iv.conformal_quantile(errors[:3], 0.8) == math.inf  # ⌈4 × 0,8⌉ = 4 > 3
    assert iv.conformal_quantile([], 0.8) == math.inf


def backtest(days: int, bucket: str = "10Y", error: float = 0.1) -> pd.DataFrame:
    """Une enchère par jour, de même erreur, réparties sur deux trimestres de test."""
    dates = pd.date_range("2020-01-01", periods=days, freq="D")
    return pd.DataFrame(
        {
            "family": "nominal_coupon", "target": "btc", "model": "moyenne_5",
            "feature_set": "toutes", "maturity_bucket": bucket, "cusip": "X",
            "auction_date": dates, "fold": dates.to_period("Q").start_time,
            "actual": 2.5, "prediction": 2.5 + error, "mean3": 2.5,
        }
    )  # fmt: skip


def test_widths_use_only_earlier_auctions_in_the_window() -> None:
    past = iv.errors(pd.concat([backtest(30, error=0.1), backtest(30, "2Y", error=0.3)]))
    widths = iv.half_widths(past, pd.Timestamp("2020-01-21"), min_errors=10)
    by_bucket = widths.set_index("maturity_bucket")["half_width"]
    assert by_bucket["10Y"] == pytest.approx(0.1)
    assert by_bucket["2Y"] == pytest.approx(0.3)
    assert widths.set_index("maturity_bucket").loc["10Y", "errors"] == 20  # 1er au 20 janvier
    assert iv.half_widths(past, pd.Timestamp("2020-01-01")).empty  # rien avant


def test_a_thin_maturity_takes_its_family_width() -> None:
    past = iv.errors(pd.concat([backtest(40, error=0.1), backtest(5, "20Y", error=0.5)]))
    widths = iv.half_widths(past, pd.Timestamp("2020-03-01"), min_errors=20)
    row = widths.set_index("maturity_bucket").loc["20Y"]
    assert bool(row["pooled"]) and row["half_width"] == pytest.approx(0.1)

    upcoming = pd.DataFrame(
        {"family": ["nominal_coupon"] * 2, "maturity_bucket": ["10Y", "7Y"], "pred": [2.0, 3.0]}
    )
    ranged = iv.attach(upcoming, widths, "pred")
    assert ranged["low"].tolist() == pytest.approx([1.9, 2.9])  # 7Y inconnu : la famille
    assert ranged["high"].tolist() == pytest.approx([2.1, 3.1])


def test_backtest_ranges_are_built_quarter_by_quarter_and_counted() -> None:
    ranges = iv.backtest_ranges(backtest(182, error=0.1))  # deux trimestres

    assert ranges["auction_date"].min() >= pd.Timestamp("2020-04-01")  # 1er trimestre : rien
    assert ranges["inside"].all()  # erreur 0,1, fourchette ±0,1 : bornes comprises
    table = iv.coverage(ranges)
    assert table.loc[0, "coverage"] == 1.0 and table.loc[0, "width"] == pytest.approx(0.2)
