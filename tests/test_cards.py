"""Liste des enchères de l'accueil et série des derniers résultats."""

from __future__ import annotations

import pandas as pd
import pytest

from tresor import app_data as ad
from tresor import cards

TODAY = pd.Timestamp("2026-12-21")


@pytest.mark.parametrize(
    ("day", "words"),
    [("2026-12-21", "Today"), ("2026-12-22", "Tomorrow"), ("2026-12-24", "Thursday"),
     ("2026-12-28", "Mon, Dec 28")],
)  # fmt: skip
def test_days_are_said_as_people_say_them(day: str, words: str) -> None:
    assert cards.when(pd.Timestamp(day), TODAY) == words


def test_the_chance_is_shown_on_its_likely_side() -> None:
    assert cards.chance(0.72) == ("weak", "7 in 10", "fewer bids")
    assert cards.chance(0.21) == ("strong", "8 in 10", "more bids")
    assert cards.chance(0.51)[0] == "even"
    assert cards.chance(float("nan"))[1] == "–"
    assert cards.chance(0.72, percent=True) == ("weak", "70%", "fewer bids")  # mode Finance


def test_the_small_curve_needs_a_past_and_a_forecast() -> None:
    assert cards.sparkline([], 2.5, 2.6) == ""
    assert cards.sparkline([2.4], 2.5, float("nan")) == ""
    assert "polyline" in cards.sparkline([2.5, 2.5], 2.5, 2.5)  # courbe plate : pas de division


def test_the_series_counts_wins_losses_and_ties() -> None:
    live = pd.DataFrame(
        {"auction_date": pd.date_range("2026-12-01", periods=12), "bench_error": 0.05,
         "error": [0.0] * 2 + [0.0] * 6 + [0.1] * 3 + [0.05]}
    )  # fmt: skip

    html = cards.form(live)

    assert "<b>6 of the last 10</b>" in html
    assert (html.count("tr-form-win"), html.count("tr-form-loss"), html.count("tr-form-tie")) == (
        6, 3, 1,
    )  # fmt: skip
    assert cards.form(live.iloc[:0]) == ""


def test_a_row_opens_on_its_drivers() -> None:
    auction = pd.Series(
        {"title": "10-year (reopening)", "auction_date": TODAY, "offering_amt": 39e9,
         "offering_estimated": 0, "pred_btc": 2.5, "bench_mean3_btc": 2.6, "chance_below": 0.8,
         "low_btc": 2.3, "high_btc": 2.7}
    )  # fmt: skip
    effects = pd.Series(dict.fromkeys(ad.DRIVER_LABELS, -0.03))

    html = cards.row(auction, [2.5, 2.6], effects, TODAY)

    assert "tr-lot-weak" in html and "8 in 10" in html and "Today" in html
    assert all(label in html for label in ad.DRIVER_LABELS.values())
    assert "Likely range" in html
    assert "Markets" not in cards.row(auction, [2.5], None, TODAY)
