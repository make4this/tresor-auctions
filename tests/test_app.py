"""Chaque page de l'application tourne et affiche les bonnes valeurs (sans navigateur)."""

from __future__ import annotations

import base64
import io
import json
import re
from html import escape, unescape
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest
from streamlit.testing.v1 import AppTest

from tresor import app_data as ad
from tresor import app_ui, cards, journal_theme, refresh
from tresor.config import CLEAN_DIR, OUTPUT_DIR
from tresor.formats import en

APP = Path(__file__).resolve().parents[1] / "app"
# Les six pages du menu, puis les pages détaillées qu'elles affichent à la demande (chacune
# tourne aussi seule).
PAGES = {
    "arena": "Auction Arena",
    "fiabilite": "Does it work?",
    "jeu": "Beat the model",
    "methodologie": "How it works",
    "donnees": "Data",
    "prochaines": "Upcoming auctions",
    "suivi": "Live track record",
    "backtest": "Model performance",
    "explorer": "History",
    "qualite": "Data quality",
}
TODAY = pd.Timestamp("2026-11-13")
pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "predictions_log.parquet").exists(), reason="données du dépôt absentes"
)


def page(name: str) -> AppTest:
    return AppTest.from_file(str(APP / "vues" / f"{name}.py"), default_timeout=60)


def main() -> AppTest:
    return AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=60)


@pytest.fixture
def today(monkeypatch: pytest.MonkeyPatch) -> pd.Timestamp:
    monkeypatch.setattr(app_ui, "today_new_york", lambda: TODAY)
    return TODAY


def replace_json(monkeypatch: pytest.MonkeyPatch, name: str, content: dict) -> None:
    original = app_ui.json_file
    monkeypatch.setattr(app_ui, "json_file",
                        lambda n: content if n == name else original(n))  # fmt: skip


@pytest.mark.parametrize(("name", "title"), PAGES.items())
def test_each_page_runs(name: str, title: str) -> None:
    app = page(name).run()

    assert not app.exception, app.exception
    assert app.title[0].value == title


def test_the_main_app_opens_on_the_home_page() -> None:
    app = main().run()

    assert not app.exception, app.exception
    html = home_html(app)
    assert (
        "CoverCast" in html and "Upcoming auctions" in html
    )  # nom du site dans le bandeau, panneau
    assert any(button.label == "Refresh now" for button in app.button)
    assert all("Academic project" not in c.value for c in app.caption)
    # Barre latérale : les deux modes en haut, puis les six pages (le jeu compris).
    assert [b.label for b in app.sidebar.button] == ["Auctions", "Finance"]
    assert len(app.sidebar.get("page_link")) == 6


def home_html(app: AppTest) -> str:
    return "\n".join(m.value for m in app.markdown)


def html_table(app: AppTest, title: str) -> pd.DataFrame:
    """Le premier tableau HTML qui suit le titre de panneau `title`, en texte brut."""
    part = home_html(app).split(f">{title}<", 1)[1].split("</table>", 1)[0]
    rows = [
        [
            unescape(re.sub(r"<[^>]+>", "", cell)).strip()
            for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row)
        ]
        for row in re.findall(r"<tr>(.*?)</tr>", part)
    ]
    return pd.DataFrame(rows[1:], columns=rows[0])


def test_the_home_page_lists_every_upcoming_auction_once(today: pd.Timestamp) -> None:
    log = pd.read_parquet(OUTPUT_DIR / "predictions_log.parquet")
    auctions = pd.read_parquet(CLEAN_DIR / "auctions.parquet")
    upcoming = ad.upcoming_table(log, auctions, today)

    app = main().run()
    html = home_html(app)
    panel = html.split("Upcoming auctions", 1)[1].split("</table>", 1)[0]

    assert not app.exception, app.exception
    assert panel.count("<tr>") == len(upcoming) + 1  # en-tête et toutes les enchères
    for row in upcoming.itertuples():
        assert f"<b>{row.title}</b>" in panel
        assert app_ui.signed_number(row.gap_btc, 3) in panel
    chances = ad.add_chances(
        upcoming, pd.read_parquet(OUTPUT_DIR / "backtest_predictions.parquet"), today
    )["chance_below"]
    assert cards.outlook(chances) in html
    first = upcoming.iloc[0]
    hero = html.split('class="tr-hero', 1)[1].split('class="tr-foot"', 1)[0]
    assert escape(app_ui.date_en(first["auction_date"], year=False)) in hero
    assert en(first["pred_btc"], 2) in hero and en(first["bench_mean3_btc"], 2) in hero
    chance = chances.iloc[0]
    count, words = ad.chance_words(chance)
    assert words in hero and hero.count("tr-up-paddle") == count  # « 7 in 10 » : 7 levés
    assert 'class="tr-track"' not in html  # plus de bandeau défilant : une seule liste
    assert html.count('<details class="tr-lot ') == len(upcoming)  # une ligne par enchère
    app.segmented_control(key="hero_view").set_value("range").run()
    shown = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][-1]["x"]
    if isinstance(shown, dict):  # Plotly encode les valeurs en binaire
        shown = np.frombuffer(base64.b64decode(shown["bdata"]), dtype=shown["dtype"])
    assert np.allclose(shown, upcoming["pred_btc"])  # une ligne par enchère, dans l'ordre


def test_the_home_page_reads_one_auction(today: pd.Timestamp) -> None:
    log = pd.read_parquet(OUTPUT_DIR / "predictions_log.parquet")
    auctions = pd.read_parquet(CLEAN_DIR / "auctions.parquet")
    upcoming = ad.upcoming_table(log, auctions, today)

    app = main().run()

    assert not app.exception, app.exception
    for index in (
        0,
        next(i for i, f in enumerate(upcoming["family"]) if f != upcoming["family"].iloc[0]),
    ):
        if index:  # une enchère de l'autre famille, choisie dans la liste
            app.selectbox[0].set_value(index).run()
        row = upcoming.iloc[index]
        html = home_html(app)
        reading = html.split('class="tr-reading"', 1)[1]
        assert f"Forecast <b>{en(row['pred_btc'], 2)}</b>" in reading
        period = app.segmented_control(key=f"focus_period_{row['family']}")
        assert period.value == ("6M" if row["family"] == "bill" else "3Y")


def test_the_expected_demand_chart_can_be_reshaped(today: pd.Timestamp) -> None:
    log = pd.read_parquet(OUTPUT_DIR / "predictions_log.parquet")
    upcoming = ad.upcoming_table(log, pd.read_parquet(CLEAN_DIR / "auctions.parquet"), today)
    app = main().run()

    def traces() -> list[dict]:
        return json.loads(app.get("plotly_chart")[0].proto.spec)["data"]

    # « Range » : une ligne par enchère, avec sa fourchette, son niveau habituel, sa prévision.
    app.segmented_control(key="hero_view").set_value("range").run()
    assert [t["name"] for t in traces()] == ["Likely range (8 in 10)", "Usual", "Forecast"]
    app.segmented_control(key="hero_horizon").set_value("7").run()
    week = upcoming[upcoming["auction_date"] < today + pd.Timedelta(days=7)]
    assert len(traces()[-1]["y"]) == len(week)
    app.pills(key="hero_families").set_value(["nominal_coupon"]).run()
    coupons = week[week["family"] == "nominal_coupon"]
    assert len(traces()[-1]["y"]) == len(coupons) if len(coupons) else True
    assert not app.exception, app.exception


def test_signed_numbers_are_rounded_before_their_colour() -> None:
    assert app_ui.signed_number(0.0004, 3) == '<span class="tr-flat">0.000</span>'
    assert app_ui.signed_number(-0.0004, 3) == '<span class="tr-flat">0.000</span>'  # pas de −0
    assert app_ui.signed_number(-0.085, 3) == '<span class="tr-down">−0.085</span>'
    assert app_ui.signed_number(4.6, 0, " bp") == '<span class="tr-up">+5 bp</span>'


def test_table_cells_can_carry_a_colour_and_long_tables_scroll() -> None:
    html = app_ui.table(["Model", "R²"], [["Ridge", ("+9.6%", "tr-better")]], right={1})

    assert '<td class="tr-right tr-better">+9.6%</td>' in html
    assert app_ui.table(["A"], [["x"]], scroll=True).startswith('<div class="tr-scroll">')


def test_a_panel_title_opens_its_guide() -> None:
    with_guide = app_ui.panel("Market today", "<table></table>", guide=["<b>VIX</b>: stress."])
    plain = app_ui.panel("Key findings", "<div></div>")

    assert '<details class="tr-help">' in with_guide and "How to read" in with_guide
    assert "<li><b>VIX</b>: stress.</li>" in with_guide
    assert "<details" not in plain and "How to read" not in plain


def test_the_data_page_shows_the_market_and_the_sources() -> None:
    market = ad.market_snapshot(pd.read_parquet(CLEAN_DIR / "market.parquet"))

    app = page("donnees").run()
    html = home_html(app)

    assert not app.exception, app.exception
    ten_year = market.set_index("series").loc["yield_10y"]
    assert f"{en(ten_year['value'], 2)}%" in html
    assert "Are the sources up to date?" in html
    app.toggle(key="quality_report").set_value(True).run()  # rapport complet, à la demande
    assert not app.exception, app.exception
    assert "Auction cleaning" in home_html(app)


def test_does_it_work_gives_the_answer_from_the_files() -> None:
    facts = ad.key_facts(
        pd.read_csv(OUTPUT_DIR / "backtest_metrics.csv"),
        pd.read_csv(OUTPUT_DIR / "strategy_summary.csv"),
        pd.read_csv(OUTPUT_DIR / "quintiles.csv"),
    )
    record = ad.signal_track_record(pd.read_parquet(OUTPUT_DIR / "backtest_predictions.parquet"))
    coupons = record.set_index("family").loc["nominal_coupon"]
    card = ad.scorecard(pd.read_csv(OUTPUT_DIR / "backtest_metrics.csv"))

    app = page("fiabilite").run()
    html = home_html(app)

    assert not app.exception, app.exception
    assert f"{en(coupons['weak_then_below'] * 100, 0)}%" in app.markdown[0].value or (
        f"{en(coupons['weak_then_below'] * 100, 0)}% of the time" in html
    )
    assert en(facts["r2_coupons"] * 100, 0, sign=True, suffix="%") in html  # erreurs évitées
    assert f"{en(facts['strategy_bp'], 1, sign=True)} bp" in html
    assert "Tracking so far" in html  # le direct, intégré
    # Les parties pour experts s'ouvrent à la demande, sans erreur.
    for part in ("scores", "models", "history"):
        app.segmented_control(key="expert_part").set_value(part).run()
        assert not app.exception, (part, app.exception)
    app.segmented_control(key="expert_part").set_value("scores").run()
    for row in card.itertuples():
        value = en(row.r2_vs_mean3 * 100, 0, sign=True) + "%"
        assert f'tr-cell tr-{row.verdict}">{value}</div>' in home_html(app)


def test_the_home_page_without_upcoming_auction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ad, "upcoming_table", lambda *args, **kwargs: pd.DataFrame())

    app = main().run()

    assert not app.exception, app.exception
    assert "No bill, note or bond auction has been announced yet." in home_html(app)


def test_the_upcoming_page_shows_every_auction_and_the_track_record(
    today: pd.Timestamp,
) -> None:
    log = pd.read_parquet(OUTPUT_DIR / "predictions_log.parquet")
    auctions = pd.read_parquet(CLEAN_DIR / "auctions.parquet")
    expected = ad.upcoming_table(log, auctions, today)

    app = page("prochaines").run()
    html = "\n".join(m.value for m in app.markdown)
    table = html.split("All announced auctions", 1)[1].split("</table>", 1)[0]

    assert not app.exception, app.exception
    rows = table.count("<tr>") - 1  # sans l'en-tête
    coming = log.loc[log["auction_date"] >= today, ["cusip", "auction_date"]]
    assert rows == len(expected) == len(coming.drop_duplicates())  # un même CUSIP peut revenir
    css = {ad.WEAK: "weak", ad.NORMAL: "normal", ad.STRONG: "strong"}
    assert re.findall(r"tr-tag tr-(\w+)", table) == [css[s] for s in expected["signal"]]
    for row in expected.itertuples():
        assert ad.format_target(row.pred_dealer_share, "dealer_share") in table
    record = ad.signal_record_table(
        ad.signal_track_record(pd.read_parquet(OUTPUT_DIR / "backtest_predictions.parquet"))
    )
    for row in record.itertuples():
        assert f"{en(row.right, 0)} ({en(row.share * 100, 0)}%)" in html
        assert f"{en(row.base * 100, 0)}%" in html


def test_the_live_page_shows_realised_results(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avant la première enchère réalisée, on simule des résultats publiés."""
    tracking = pd.read_parquet(OUTPUT_DIR / "live_tracking.parquet")
    tracking["actual"] = tracking["bench_mean3"] + 0.05
    first = tracking["cusip"].iloc[0]
    tracking["status"] = np.where(tracking["cusip"] == first, "en_attente", "realisee")
    tracking["error"] = tracking["actual"] - tracking["pred"]
    tracking["bench_error"] = tracking["actual"] - tracking["bench_mean3"]
    original = app_ui.parquet
    monkeypatch.setattr(
        app_ui, "parquet",
        lambda name, folder="output": tracking if name == "live_tracking.parquet"
        else original(name, folder),
    )  # fmt: skip

    app = page("suivi").run()
    auctions = tracking.drop_duplicates(["cusip", "auction_date"])

    assert not app.exception, app.exception
    results_in = en(len(auctions) - 1, 0)  # toutes réalisées sauf une
    assert f'<div class="tr-value">{results_in}</div><div class="tr-text">results in' in home_html(
        app
    )
    assert len(app.get("plotly_chart")) == 2  # prévu contre réalisé, gain cumulé
    app.segmented_control[0].set_value("dealer_share").run()
    table = html_table(app, "Results")
    realised = tracking[(tracking["model"] == "moyenne_5") & (tracking["target"] == "dealer_share")]
    realised = realised[realised["status"] == "realisee"].sort_values(["auction_date", "cusip"])
    expected = [ad.format_target(v, "dealer_share") for v in realised["pred"]]
    assert list(table["Forecast"]) == expected[::-1]  # les plus récentes d'abord
    winners = [  # parts : comparées en %, à 1 décimale, comme à l'écran
        ad.closer(e * 100, b * 100, 1)
        for e, b in zip(realised["error"], realised["bench_error"], strict=True)
    ]
    labels = {ad.FORECAST: "Forecast", ad.LAST3: "Usual", ad.TIE: "Tie"}
    assert list(table["Closer"]) == [labels[w] for w in winners[::-1]]
    wins = en(winners.count(ad.FORECAST), 0)
    assert f"last-3 average for {wins} of {en(len(winners), 0)} auctions" in home_html(app)


def test_the_explorer_follows_the_selection_without_rescaling_the_bid_to_cover() -> None:
    app = page("explorer").run()
    trace = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]["y"]
    if isinstance(trace, dict):  # Plotly encode les valeurs en binaire
        trace = np.frombuffer(base64.b64decode(trace["bdata"]), dtype=trace["dtype"])
    features = pd.read_parquet(CLEAN_DIR / "features.parquet")
    history = features[
        (features["maturity_bucket"] == "10Y")
        & (features["status"] == "completed")
        & (features["auction_date"] >= "2009-01-01")
    ].dropna(subset=["btc"])
    assert np.allclose(sorted(trace), sorted(history["btc"]))

    summary = ad.error_summary(
        ad.explorer_series(
            features, pd.read_parquet(OUTPUT_DIR / "backtest_predictions.parquet"),
            "nominal_coupon", "10Y", "btc",
        )
    )  # fmt: skip
    html = home_html(app)
    assert f'<div class="tr-value">{en(summary["forecast"], 2)}</div>' in html
    assert f'<div class="tr-value">{en(summary["last3"], 2)}</div>' in html

    app.selectbox[0].set_value("bill").run()
    app.selectbox[1].set_value("26W").run()
    app.selectbox[2].set_value("dealer_share").run()
    assert not app.exception, app.exception
    assert "\xa0pts</div>" in home_html(app)  # erreur des parts en points de %


def test_the_backtest_page_defaults_and_tabs() -> None:
    app = page("backtest").run()

    assert app.selectbox[1].value == "moyenne_5"  # modèle de référence par défaut
    strategy = html_table(app, "Strategy results, 2014-2026")
    assert strategy["Trades"].iloc[0] == "1,004"  # période 2014-2026
    scores = html_table(app, "Scores by model").set_index("Model")
    metrics = pd.read_csv(OUTPUT_DIR / "backtest_metrics.csv")
    row = metrics[
        (metrics["family"] == "nominal_coupon") & (metrics["period"] == "2020-2026")
        & (metrics["feature_set"] == "toutes") & (metrics["model"] == "moyenne_5")
        & (metrics["target"] == "btc")
    ].iloc[0]  # fmt: skip
    assert scores.loc["5-model average", "Bid-to-cover"].startswith(
        en(row["r2_vs_mean3"] * 100, 1, sign=True)
    )
    # La correction de la part des dealers est dite sous « In short », pour les notes et bonds.
    in_short = "".join(m.value for m in app.markdown if "In short" in m.value)
    assert "Dealer share, notes &amp; bonds" in in_short and "no longer worse" in in_short
    app.selectbox[0].set_value("tail_bp").run()
    app.selectbox[1].set_value("lightgbm").run()
    app.selectbox[2].set_value("dealer_share").run()
    app.segmented_control[0].set_value("bill").run()
    assert not app.exception, app.exception


def test_the_quality_page_survives_a_failing_check(monkeypatch: pytest.MonkeyPatch) -> None:
    quality = json.loads((OUTPUT_DIR / "data_quality.json").read_text())
    quality["market"]["rates_outside_bounds"] = 2
    quality["sources"]["cboe_vix"]["status"] = "rouge"
    replace_json(monkeypatch, "data_quality.json", quality)

    app = page("qualite").run()

    assert not app.exception, app.exception
    sources = html_table(app, "Sources").set_index("Source")
    assert sources.loc["Cboe: VIX", "Status"] == "Problem"
    checks = html_table(app, "Checks").set_index("Check")
    assert checks.loc["Market: rates out of bounds", "Cases found"] == "2"


FETCH_FAILED = {
    "run_at": "2026-11-14T23:17:00+00:00",
    "failed": ["fiscaldata_auctions"],
    "sources": {
        "cboe_vix": {
            "ok": True,
            "rows": 9,
            "last_date": "2026-11-13",
            "last_success_at": "2026-11-14T23:17:00+00:00",
        },  # fmt: skip
        "fiscaldata_auctions": {
            "ok": False,
            "error": "FetchError : HTTP 503",
            "last_success_at": "2026-11-13T23:20:00+00:00",
        },  # fmt: skip
        "fiscaldata_debt": {
            "ok": False,
            "error": "FetchError : HTTP 503",
            "last_success_at": None,  # jamais réussie
        },
    },
}


def test_a_source_outage_is_shown_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    replace_json(monkeypatch, "fetch_status.json", FETCH_FAILED)

    app = page("qualite").run()
    main_app = main().run()

    assert not app.exception, app.exception
    assert any("2 source(s) failed" in w.value and "Fiscal Data: auction results" in w.value
               for w in app.warning)  # fmt: skip
    downloads = html_table(app, "Last download")
    assert list(downloads["Result"]) == ["Failed", "Failed", "Received"]  # échecs d'abord
    assert list(downloads["Last success"][:2]) == [
        "Fri, Nov 13, 2026, 6:20 PM ET",
        "unknown",  # jamais réussie : la page ne doit pas planter
    ]
    assert downloads["Error"][0] == "FetchError : HTTP 503"
    assert "2 source(s) failed to update" in home_html(main_app)  # dans le bandeau du haut


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("2026-11-14T20:31:56+00:00", "Sat, Nov 14, 2026, 3:31 PM ET"),
        ("2026-11-14T14:05:00+00:00", "Sat, Nov 14, 2026, 9:05 AM ET"),
        ("2026-07-06T03:00:00+00:00", "Sun, Jul 5, 2026, 11:00 PM ET"),  # heure d'été
        (None, "unknown"),
        (float("nan"), "unknown"),
        ("", "unknown"),
        ("2026-11-14", "unknown"),  # sans fuseau
        ("pas une date", "unknown"),
    ],
)
def test_moments_are_shown_in_new_york_time(text: object, shown: str) -> None:
    assert app_ui.moment_en(text) == shown


def test_a_complete_download_is_said_and_a_missing_report_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    complete = {
        **FETCH_FAILED,
        "failed": [],
        "sources": {"cboe_vix": FETCH_FAILED["sources"]["cboe_vix"]},
    }
    replace_json(monkeypatch, "fetch_status.json", complete)
    app = main().run()
    assert "failed to update" not in home_html(app)  # rien à signaler

    replace_json(monkeypatch, "fetch_status.json", {})
    quality = page("qualite").run()
    assert not quality.exception, quality.exception
    assert not quality.warning or all("failed" not in w.value for w in quality.warning)
    assert "Download report missing" in home_html(quality)


def test_a_broken_status_file_does_not_break_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    replace_json(monkeypatch, "live_status.json", {"run_at": "pas une date"})

    app = main().run()

    assert not app.exception, app.exception
    assert "Data updated unknown" in home_html(app)


def click_update(app: AppTest) -> AppTest:
    next(b for b in app.button if b.label == "Refresh now").click().run()
    return app


def test_the_update_button_shows_a_provisional_prediction(
    monkeypatch: pytest.MonkeyPatch, today: pd.Timestamp
) -> None:
    log = pd.read_parquet(OUTPUT_DIR / "predictions_log.parquet").drop(columns="predicted_at")
    provisional = log.assign(
        pred=log["pred"] + 1.0, computed_at=pd.Timestamp("2026-11-13 18:00", tz="UTC")
    )
    monkeypatch.setattr(refresh, "light_refresh", lambda: (provisional, None))

    app = click_update(main().run())
    assert any("Provisional forecast ready" in s.value for s in app.success)
    # La prévision provisoire est affichée sur l'accueil, sous la liste des enchères.

    assert not app.exception, app.exception
    assert "provisional" in app.session_state
    assert any("Provisional forecast" in expander.label for expander in app.expander)
    box = next(e for e in app.expander if "Provisional forecast" in e.label)
    fresh = "\n".join(m.value for m in box.markdown)  # le tableau provisoire, pas le journal
    expected = ad.upcoming_table(
        provisional.assign(predicted_at=provisional["computed_at"]),
        pd.read_parquet(CLEAN_DIR / "auctions.parquet"),
        today,
    )
    assert fresh.count("<tr>") == len(expected) + 1
    for value in expected["pred_btc"]:
        # La prévision, suivie de sa fourchette en petit (tr-range).
        assert f'<td class="tr-right">{en(value, 2)}<div class="tr-range">' in fresh


@pytest.mark.parametrize(
    ("error", "kind", "text"),
    [
        (refresh.ModelsUnavailable("absents"), "warning", "Models are not available"),
        (refresh.RefreshBusy("occupé"), "info", "already running"),
        (ValueError("format imprévu"), "error", "format imprévu"),
    ],
)
def test_the_update_button_explains_each_failure(
    monkeypatch: pytest.MonkeyPatch, error: Exception, kind: str, text: str
) -> None:
    def broken() -> None:
        raise error

    monkeypatch.setattr(refresh, "light_refresh", broken)

    app = click_update(main().run())

    assert not app.exception, app.exception
    assert any(text in element.value for element in getattr(app, kind))


def test_a_partial_update_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    log = pd.read_parquet(OUTPUT_DIR / "predictions_log.parquet").drop(columns="predicted_at")
    provisional = log.assign(computed_at=pd.Timestamp("2026-11-13 18:00", tz="UTC"))
    message = "Sources en échec : treasurydirect_upcoming"
    monkeypatch.setattr(refresh, "light_refresh", lambda: (provisional, message))

    app = click_update(main().run())

    assert any("Partial refresh" in w.value for w in app.warning)


def test_a_rewritten_file_is_read_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_ui, "OUTPUT_DIR", tmp_path)
    path = tmp_path / "etat.json"
    path.write_text('{"version": 1}')
    assert app_ui.json_file("etat.json") == {"version": 1}

    path.write_text('{"version": 22}')  # le passage du soir réécrit le fichier

    assert app_ui.json_file("etat.json") == {"version": 22}
    path.write_text("pas du json")
    assert app_ui.json_file("etat.json") == {}


def test_the_dataset_page_offers_each_file_without_restricted_columns() -> None:
    app = page("donnees").run()

    assert not app.exception, app.exception
    assert len(app.get("download_button")) == 3
    for name, folder in (
        ("auctions.parquet", "clean"),
        ("features.parquet", "clean"),
        ("live_tracking.parquet", "output"),
    ):
        source = pd.read_parquet((CLEAN_DIR if folder == "clean" else OUTPUT_DIR) / name)
        shared = pd.read_csv(io.BytesIO(app_ui.public_csv(name, folder=folder)))
        assert len(shared) == len(source)  # toutes les lignes
        assert not set(ad.RESTRICTED_COLUMNS) & set(shared.columns)  # rediffusion limitée
        assert set(shared.columns) == set(source.columns) - set(ad.RESTRICTED_COLUMNS)
    html = home_html(app)
    assert "Predictor: " in html and "<code>btc</code>" in html  # guide des colonnes


def test_the_method_page_quotes_the_files() -> None:
    r2 = ad.backtest_r2(pd.read_csv(OUTPUT_DIR / "backtest_metrics.csv"))
    coupons = r2.set_index(["family", "target"]).loc[("nominal_coupon", "btc"), "r2_vs_mean3"]

    app = page("methodologie").run()

    assert not app.exception, app.exception
    text = " ".join(m.value for m in app.markdown)
    assert f"{en(coupons * 100, 1, sign=True)}% R²" in text
    assert "LLM" not in text and not app.caption  # ni mention des LLM ni versions sur le site
    html = " ".join(m.value for m in app.markdown)
    assert "Without FRED and Cboe data" in html  # expérience du 21 décembre 2026
    assert "Three more free sources" in html  # et celle du 22


def test_the_sidebar_links_every_page() -> None:
    app = main().run()

    links = [link.label for link in app.sidebar.get("page_link")]  # la barre latérale
    assert links == [
        "This week", "Auction Arena", "Does it work?", "Beat the model", "How it works", "Data",
    ]  # fmt: skip
    html = home_html(app)
    assert "draw more or fewer bids than usual?" in html  # phrase d'accueil
    assert "Is it any good?" in html


def test_a_full_game_of_beat_the_model() -> None:
    app = page("jeu").run()
    assert not app.exception, app.exception
    assert "Auction 1 of 10" in " ".join(m.value for m in app.markdown)
    assert not app.number_input  # rien à taper : le résultat n'est jamais proposé
    for turn in range(10):
        before = " ".join(m.value for m in app.markdown)
        assert "The auction drew" not in before  # la réponse ne s'affiche qu'après le choix
        choice = "Higher" if turn % 2 else "Lower"
        next(b for b in app.button if b.label == choice).click().run()
        assert not app.exception, app.exception
        assert any("The auction drew" in m.value for m in app.markdown)
        label = next(b.label for b in app.button if b.label in ("Next auction", "See my score"))
        next(b for b in app.button if b.label == label).click().run()
    assert not app.exception, app.exception
    html = " ".join(m.value for m in app.markdown)
    assert "your right calls" in html and "a coin flip" in html
    score = app.code[0].value  # le score à partager : deux lignes de dix carrés
    assert score.startswith("CoverCast · Daily challenge")
    assert score.count("🟩") + score.count("🟥") == 20
    next(b for b in app.button if b.label == "Play a practice game").click().run()
    assert "Auction 1 of 10" in " ".join(m.value for m in app.markdown)


def test_the_daily_challenge_is_the_same_for_everyone() -> None:
    first, second = page("jeu").run(), page("jeu").run()

    assert first.session_state["game"]["seed"] == second.session_state["game"]["seed"]


def test_the_arena_replays_a_real_past_auction() -> None:
    app = page("arena").run()

    assert not app.exception, app.exception
    frame = app.get("iframe")[0].proto.srcdoc
    lot = app_ui.arena_lots().iloc[0]
    assert '"mode": "replay"' in frame and f'"cusip": "{lot["cusip"]}"' in frame
    assert "__ARENA_DATA__" not in frame and "__PIXELS__" not in frame
    assert "Illustrative" in frame  # la part reconstituée est dite telle quelle
    text = " ".join(m.value for m in app.markdown)
    assert "Model vs market" in text and "What the model leans on" in text


def test_a_link_opens_the_arena_on_one_auction() -> None:
    lot = app_ui.arena_lots().iloc[5]
    app = page("arena")
    app.query_params["lot"] = str(lot["cusip"])
    app.query_params["date"] = f"{lot['auction_date']:%Y-%m-%d}"
    app.run()

    assert not app.exception, app.exception
    frame = app.get("iframe")[0].proto.srcdoc
    assert f'"cusip": "{lot["cusip"]}"' in frame and '"mode": "replay"' in frame


def test_the_mode_button_switches_between_game_and_finance() -> None:
    app = main().run()
    finance = app_ui.FINANCE_CSS.strip()
    assert all(m.value.strip() != finance for m in app.markdown)  # jeu par défaut
    assert "tr-sprite" in home_html(app)

    app.button(key="sb_mode_finance").click().run()  # en haut de la barre latérale

    assert not app.exception, app.exception
    assert any(m.value.strip() == finance for m in app.markdown)
    assert app_ui.LOGO_FINANCE in home_html(app)
    assert "finance" in app.query_params["mode"]  # le mode se partage par l'adresse

    app.button(key="sb_mode_game").click().run()  # et l'on revient au jeu
    assert not app.exception, app.exception
    assert all(m.value.strip() != finance for m in app.markdown)
    assert "mode" not in app.query_params


def test_the_dark_theme_turns_finance_mode_to_night() -> None:
    app = main()
    app.session_state[app_ui.MODE_KEY] = app_ui.FINANCE
    app.run()
    app.button(key="sb_theme_night").click().run()  # en bas de la barre latérale

    assert not app.exception, app.exception
    night = app_ui.FINANCE_NIGHT_CSS.strip()
    assert any(m.value.strip() == night for m in app.markdown)
    assert journal_theme.PAPER not in night  # plus aucun fond blanc
    assert app.query_params["theme"] == "night"
    with (
        patch.object(app_ui, "site_mode", return_value=app_ui.FINANCE),
        patch.object(app_ui, "site_theme", return_value=app_ui.NIGHT),
    ):
        figure = app_ui.style(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])))
    assert figure.layout.plot_bgcolor == journal_theme.DAY_TO_NIGHT[journal_theme.CARD]


def test_a_link_opens_the_site_in_finance_mode() -> None:
    app = main()
    app.query_params["mode"] = "finance"
    app.run()

    assert not app.exception, app.exception
    assert app.session_state[app_ui.MODE_KEY] == app_ui.FINANCE
    # Style Polymarket : la prochaine enchère en jauge, les suivantes en pourcentages.
    html = "".join(m.value for m in app.markdown)
    assert 'class="tr-gauge' in html and 'class="tr-pip' not in html
    assert '% chance"' not in html and "0%</b>" in html


def test_the_home_page_shows_the_latest_results_with_their_grade() -> None:
    live = ad.live_results(pd.read_parquet(OUTPUT_DIR / "live_tracking.parquet"), "btc")

    html = home_html(main().run())

    panel = html.split(">Latest results<", 1)[1].split("tr-footer", 1)[0]
    assert panel.count('class="tr-result"') == 3
    assert f'<div class="tr-result-value">{en(live["actual"].iloc[-1], 2)}</div>' in panel
    assert "tr-grade-" in panel
    assert "Not investment advice" in html and "not endorsed or certified" in html


def test_an_old_update_is_said_in_the_header() -> None:
    monday = pd.Timestamp("2026-12-21")

    assert app_ui.stale_since("2026-12-17T23:20:00+00:00", monday) == ""  # deux jours ouvrés
    assert app_ui.stale_since("2026-12-16T23:20:00+00:00", monday) == "Wed, Dec 16"
    assert app_ui.stale_since("pas une date", monday) == ""


def test_the_arena_is_an_isometric_room_with_a_countdown() -> None:
    lot = app_ui.arena_lots().iloc[0]
    app = page("arena").run()

    assert not app.exception, app.exception
    srcdoc = app.get("iframe")[0].proto.srcdoc
    assert 'width="320" height="184"' in srcdoc and "function isoBox(" in srcdoc  # la salle 3D
    assert 'id="count"' in srcdoc and "Hammer in" in srcdoc  # le compte à rebours
    assert '"iso": "' in srcdoc and str(lot["auction_date"].year) in srcdoc


def test_the_arena_link_works_twice() -> None:
    lots = app_ui.arena_lots()
    app = page("arena")
    for index in (5, 9, 5):
        app.query_params["lot"] = str(lots.iloc[index]["cusip"])
        app.query_params["date"] = f"{lots.iloc[index]['auction_date']:%Y-%m-%d}"
        app.run()
        assert not app.exception, app.exception
        assert f'"cusip": "{lots.iloc[index]["cusip"]}"' in app.get("iframe")[0].proto.srcdoc
        assert "lot" not in app.query_params


def test_the_arena_turns_into_a_chart_in_finance_mode() -> None:
    app = page("arena")
    app.session_state[app_ui.MODE_KEY] = app_ui.FINANCE
    app.run()

    assert not app.exception, app.exception
    srcdoc = app.get("iframe")[0].proto.srcdoc
    assert "const FIN = \"finance\" === 'finance'" in srcdoc
    assert journal_theme.PAPER in srcdoc and "#0B1220" not in srcdoc  # le papier clair


def test_finance_mode_puts_charts_back_on_the_light_journal_palette() -> None:
    figure = go.Figure(go.Scatter(x=[1, 2], y=[1, 2], line={"color": app_ui.PRIMARY}))
    with patch.object(app_ui, "site_mode", return_value=app_ui.FINANCE):
        styled = app_ui.style(figure)
    assert styled.data[0].line.color == journal_theme.PRIMARY
    assert styled.layout.plot_bgcolor == journal_theme.CARD


def test_finance_mode_uses_plain_page_names_and_hides_the_game() -> None:
    app = main()
    app.session_state[app_ui.MODE_KEY] = app_ui.FINANCE
    app.run()

    assert not app.exception, app.exception
    pages = [link.label for link in app.sidebar.get("page_link")]  # la barre latérale
    assert pages == ["Overview", "Auction replay", "Track record", "Methodology", "Data"]
    css = next(m.value for m in app.markdown if m.value.strip() == app_ui.FINANCE_CSS.strip())
    assert "st-key-next_jeu" in css  # les liens vers le jeu, dans les pages, sont masqués


def test_the_method_page_tells_one_real_auction() -> None:
    html = home_html(page("methodologie").run())

    assert html.count('class="tr-scene"') == 5
    assert "Five models vote" in html and "The result" in html


def test_the_live_score_counts_ties_apart() -> None:
    live = pd.DataFrame(
        {
            "family": ["bill", "bill", "bill", "nominal_coupon"],
            "error": [0.01, 0.10, 0.051, 0.2],
            "bench_error": [0.05, 0.02, -0.049, 0.1],
        }
    )
    score = ad.live_record(live).set_index("family")

    assert score.loc["bill", ["wins", "losses", "ties"]].tolist() == [1, 1, 1]
    assert score.loc["nominal_coupon", ["wins", "losses", "ties"]].tolist() == [0, 1, 0]
    assert score.loc["nominal_coupon", "gain"] == pytest.approx(-3)
