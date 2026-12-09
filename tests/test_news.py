"""Indices d'actualité : lecture des fichiers et dates de publication prudentes."""

from __future__ import annotations

import io
import zipfile

import pandas as pd
import pytest

from tresor.clean.market import OPTIONAL_TABLES, _weekly_monday
from tresor.features import minimum_publication_dates
from tresor.sources import news
from tresor.sources.raw import RawDataError


def _xlsx(rows: list[tuple[str, str]]) -> bytes:
    """Petit classeur : feuilles Methodology et Data ; en-tête en texte partagé."""
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    workbook = (f'<workbook {ns}><sheets><sheet name="Methodology" sheetId="1"/>'
                '<sheet name="Data" sheetId="2"/></sheets></workbook>')  # fmt: skip
    shared = f"<sst {ns}><si><t>date</t></si><si><t>News Sentiment</t></si></sst>"
    cells = '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
    for i, (day, value) in enumerate(rows, start=2):
        cells += f'<row r="{i}"><c r="A{i}"><v>{day}</v></c><c r="B{i}"><v>{value}</v></c></row>'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/sharedStrings.xml", shared)
        archive.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData/></worksheet>")
        archive.writestr(
            "xl/worksheets/sheet2.xml",
            f"<worksheet {ns}><sheetData>{cells}</sheetData></worksheet>",
        )
    return buffer.getvalue()


def test_parse_epu_reads_day_month_year():
    text = "day,month,year,daily_policy_index\n31,12,1999,80\n2,1,2026,150.5\n3,1,2026,\n"
    frame = news.parse_epu(text)
    assert frame.to_dict("records") == [{"date": "2026-01-02", "value": "150.5"}]


def test_parse_epu_rejects_unknown_format():
    with pytest.raises(RawDataError):
        news.parse_epu("date,value\n2026-01-02,1\n")


def test_parse_sentiment_reads_excel_day_numbers():
    frame = news.parse_sentiment(_xlsx([("46362", "0.11"), ("46361", "-0.2")]))
    assert frame["date"].tolist() == ["2026-12-05", "2026-12-06"]
    assert frame["value"].tolist() == ["-0.2", "0.11"]


def test_parse_sentiment_rejects_non_xlsx():
    with pytest.raises(RawDataError):
        news.parse_sentiment(b"<html>maintenance</html>")


def test_weekly_indices_wait_for_the_monday_update():
    dates = pd.Series(pd.to_datetime(["2026-12-06", "2026-12-07", "2026-12-12"]))  # dim, lun, sam
    known = _weekly_monday(dates)
    # Dimanche : mis en ligne le lundi 7 ; lundi et samedi : le lundi 14 ; +2 jours de marge.
    assert known.dt.strftime("%Y-%m-%d").tolist() == ["2026-12-09", "2026-12-16", "2026-12-16"]
    assert (known > dates).all()


@pytest.mark.parametrize(
    "table", ["news_policy_uncertainty", "frbsf_news_sentiment", "news_geopolitical_risk"]
)
def test_news_values_are_never_known_the_same_day(table):
    raw = pd.DataFrame({"date": ["2026-12-04", "2026-12-05", "2026-12-06"], "value": "1"})
    market = OPTIONAL_TABLES[table](raw)
    assert (market["available_at"] >= minimum_publication_dates(market)).all()
    assert (market["available_at"] > market["date"]).all()
