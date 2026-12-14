"""Salle des ventes : reconstitution fidèle aux totaux publiés, prévisions faites avant."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from tresor import arena
from tresor import models as md


def test_the_bid_script_adds_up_to_the_real_auction() -> None:
    script = arena.bid_script(total_tendered=56.6e9, btc=2.57, seed=7)

    assert len(script) == arena.BID_COUNT
    assert sum(bid["amount"] for bid in script) == pytest.approx(56.6e9)
    assert script[-1]["total"] == 56.6e9 and script[-1]["cover"] == 2.57
    assert all(bid["amount"] > 0 for bid in script)
    covers = [bid["cover"] for bid in script]
    assert covers == sorted(covers)  # la couverture ne fait que monter
    times = [bid["before_close"] for bid in script]
    assert times == sorted(times, reverse=True) and 0 < times[-1] <= arena.WINDOW_SECONDS + 2
    paddles = [bid["paddle"] for bid in script]
    assert set(paddles) <= set(arena.PADDLES)
    assert all(a != b for a, b in zip(paddles, paddles[1:], strict=False))


def test_the_same_seed_gives_the_same_replay() -> None:
    assert arena.bid_script(1e9, 2.0, seed=3) == arena.bid_script(1e9, 2.0, seed=3)
    assert arena.bid_script(1e9, 2.0, seed=3) != arena.bid_script(1e9, 2.0, seed=4)


def auctions() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": ["AAA", "BBB"], "auction_date": pd.to_datetime(["2026-12-10", "2025-06-12"]),
            "family": ["nominal_coupon", "bill"], "maturity_bucket": ["30Y", "13W"],
            "reopening": [True, False], "offering_amt": [22e9, 80e9],
            "total_tendered": [56.6e9, 230e9], "total_accepted": [22e9, 80e9],
            "btc": [2.57, 2.875], "high_yield": [5.3, np.nan], "high_discnt_rate": [np.nan, 4.2],
            "dealer_share": [0.081, 0.3], "direct_share": [0.211, 0.1],
            "indirect_share": [0.708, 0.6],
        }
    )  # fmt: skip


def backtest() -> pd.DataFrame:
    rows = []
    for cusip, day, family, bucket, pred in [
        ("AAA", "2026-12-10", "nominal_coupon", "30Y", 2.40),
        ("BBB", "2025-06-12", "bill", "13W", 2.90),
    ]:
        for target, value in [("btc", pred), ("dealer_share", 0.1), ("indirect_share", 0.6)]:
            rows.append(
                {
                    "cusip": cusip, "auction_date": pd.Timestamp(day), "family": family,
                    "maturity_bucket": bucket, "target": target, "model": md.ENSEMBLE,
                    "feature_set": "toutes", "prediction": value, "actual": 2.5,
                    "mean3": 2.5, "fold": "2025Q1",
                }
            )  # fmt: skip
    return pd.DataFrame(rows)


def tracking() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": ["AAA"] * 3, "auction_date": [pd.Timestamp("2026-12-10")] * 3,
            "family": ["nominal_coupon"] * 3, "maturity_bucket": ["30Y"] * 3,
            "target": ["btc", "dealer_share", "indirect_share"], "model": [md.ENSEMBLE] * 3,
            "status": ["realisee"] * 3, "pred": [2.52, 0.105, 0.698],
            "actual": [2.57, 0.081, 0.708],
            "bench_mean3": [2.50, 0.1, 0.7], "error": [0.05, -0.02, 0.01],
        }
    )  # fmt: skip


def test_realised_lots_prefer_the_live_record(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(arena.ad, "live_ranges",
                        lambda t, b: t[["cusip", "auction_date"]].drop_duplicates()
                        .assign(low=2.38, high=2.66))  # fmt: skip
    monkeypatch.setattr(arena.iv, "backtest_ranges",
                        lambda b: b[["cusip", "auction_date"]].drop_duplicates()
                        .assign(low=2.0, high=3.0))  # fmt: skip

    lots = arena.realised_lots(auctions(), backtest(), tracking())

    assert list(lots["cusip"]) == ["AAA", "BBB"]  # la plus récente d'abord
    live, past = lots.iloc[0], lots.iloc[1]
    assert live["source"] == arena.LIVE and live["prediction_btc"] == 2.52
    assert (live["low"], live["high"], live["mean3"]) == (2.38, 2.66, 2.50)
    assert past["source"] == arena.BACKTEST and past["prediction_btc"] == 2.90
    assert live["rate"] == 5.3 and past["rate"] == 4.2  # taux de rendement, ou d'escompte


def test_a_replay_payload_carries_real_facts_and_labelled_illustration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(arena.ad, "live_ranges",
                        lambda t, b: t[["cusip", "auction_date"]].drop_duplicates()
                        .assign(low=2.38, high=2.66))  # fmt: skip
    lots = arena.realised_lots(auctions(), backtest().iloc[:0], tracking())

    payload = arena.lot_payload(lots.iloc[0], seed=1)

    json.dumps(payload)  # la page le reçoit en JSON
    assert payload["mode"] == "replay" and payload["title"] == "30-year bond (reopening)"
    assert payload["actual"]["btc"] == 2.57 and payload["rate"] == 5.3
    assert payload["model"]["btc"] == 2.52 and payload["model"]["live"]
    assert payload["bids"][-1]["cover"] == 2.57
    assert payload["close"] == "13:00"


def test_an_upcoming_lot_has_a_forecast_but_no_bids() -> None:
    row = pd.Series(
        {
            "cusip": "CCC", "auction_date": pd.Timestamp("2026-12-14"), "family": "bill",
            "maturity_bucket": "13W", "reopening": False, "offering_amt": 95e9,
            "offering_estimated": False, "pred_btc": 2.68, "low_btc": 2.42, "high_btc": 2.95,
            "bench_mean3_btc": 2.68, "signal": "normal", "pred_dealer_share": 0.326,
            "pred_indirect_share": 0.614,
        }
    )  # fmt: skip

    payload = arena.preview_payload(row)

    json.dumps(payload)
    assert payload["mode"] == "preview" and "bids" not in payload
    assert payload["title"] == "13-week bill" and payload["close"] == "11:30"


def test_every_pixel_sprite_is_a_clean_grid() -> None:
    from tresor import pixels

    allowed = set(pixels.PALETTE) | set(".123456")
    for name, grid in pixels.SPRITES.items():
        assert len({len(row) for row in grid}) == 1, name  # lignes de même longueur
        assert set("".join(grid)) <= allowed, name
    for row, line in {**pixels.AUCTIONEER_TALK, **pixels.AUCTIONEER_BLINK}.items():
        assert len(line) == len(pixels.AUCTIONEER[row])
    for char, glyph in pixels.FONT.items():
        assert len(glyph) == 5 and len({len(r) for r in glyph}) == 1, char
    assert pixels.text_width("27") == 7
    json.dumps(pixels.bundle())
    assert pixels.logo().startswith("<svg") and 'shape-rendering="crispEdges"' in pixels.logo()
