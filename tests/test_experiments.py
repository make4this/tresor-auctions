"""Expériences de reports/experiments : rien de futur dans les variables testées."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "reports/experiments" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_value_published_on_auction_day_is_not_used() -> None:
    sources = load("new_sources")
    dates = pd.Series(pd.to_datetime(["2026-12-10", "2026-12-11", "2026-12-14"]))
    seen = pd.Series(pd.to_datetime(["2026-12-09", "2026-12-11"]))

    values = sources.known_before(dates, seen, np.array([1.0, 2.0]))

    # Le 11 : la valeur publiée ce jour-là ne compte pas encore ; le 14 : elle compte.
    assert list(values) == [1.0, 1.0, 2.0]


def test_the_light_model_keeps_every_input_but_the_seven_removed() -> None:
    light = load("sans_fred_cboe")

    full, without = light.SETS["toutes"], light.SETS["sans_fred_cboe"]
    assert set(full) - set(without) == set(light.REMOVED)
    assert len(without) == len(full) - 7
