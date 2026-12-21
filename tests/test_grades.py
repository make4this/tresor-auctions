"""Notes de demande A à F, calendrier et fiche de la semaine."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tresor import cards, exports, grades


def series(values: list[float], bucket: str = "5Y", reopening: bool = False) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": [f"{bucket}{reopening:d}{i}" for i in range(len(values))],
            "auction_date": pd.date_range("2024-01-31", periods=len(values), freq="ME"),
            "family": "nominal_coupon",
            "maturity_bucket": bucket,
            "reopening": reopening,
            "btc": values,
            "indirect_share": [0.6 + (v - 2.5) / 10 for v in values],
        }
    )


FLAT = [2.4, 2.6] * 6


@pytest.mark.parametrize(
    ("score", "letter"),
    [(1.0, "A"), (0.35, "B"), (0.0, "C"), (-0.35, "C"), (-0.36, "D"), (-1.01, "F"), (np.nan, "")],
)
def test_each_score_has_its_letter(score: float, letter: str) -> None:
    assert grades.letter(score) == letter


def test_a_grade_compares_with_earlier_auctions_only() -> None:
    table = grades.grade(series([*FLAT, 2.9, 2.5]))

    assert list(table["grade"][: grades.MINIMUM]) == [""] * grades.MINIMUM  # série trop courte
    assert table["grade"].iloc[12] == "A"
    # Une enchère de plus ne change aucune note déjà donnée.
    longer = grades.grade(series([*FLAT, 2.9, 2.5, 1.0]))
    pd.testing.assert_frame_equal(longer.iloc[:14], table)


def test_new_long_bonds_and_reopenings_are_graded_apart() -> None:
    both = pd.concat([series([*FLAT, 2.5], "10Y"), series([v + 1 for v in FLAT], "10Y", True)])

    table = grades.grade(both).set_index("cusip")

    assert table.loc["10Y012", "grade"] == "C"  # comparée aux seules nouvelles émissions


def test_the_calendar_uses_the_closing_time_when_it_is_known() -> None:
    day = pd.Timestamp("2026-12-22")
    events = [
        {"cusip": "A", "day": day, "time": "01:00 PM", "title": "5-year, note", "text": "x" * 90},
        {"cusip": "B", "day": day, "time": "", "title": "4-week", "text": "y"},
    ]

    text = exports.calendar(events, pd.Timestamp("2026-12-21", tz="UTC"), "https://x.y").decode()

    assert "DTSTART:20261222T173000Z\r\nDTEND:20261222T180000Z" in text  # 13 h à New York
    assert "DTSTART;VALUE=DATE:20261222\r\nDTEND;VALUE=DATE:20261223" in text
    assert "SUMMARY:5-year\\, note" in text
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert text.count("BEGIN:VEVENT") == text.count("END:VEVENT") == 2


def test_the_brief_escapes_its_text() -> None:
    row = ["Tue", "<b>5-year</b>", "$70bn", "2.4", "2.5", "–", "8 in 10 fewer bids"]

    html = exports.brief("Dec 21", "today", [row], [], "Score", "https://x.y").decode()

    assert "&lt;b&gt;5-year" in html and "<b>5-year" not in html
    assert "Not investment advice" in html


def test_only_a_rare_miss_is_called_a_surprise() -> None:
    past = pd.Series(np.linspace(0, 0.3, 100))

    assert cards.surprise(0.1, past) == ""
    assert cards.surprise(-0.29, past).startswith("A bigger miss than 9")
