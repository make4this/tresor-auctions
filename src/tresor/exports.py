"""Ce que le visiteur emporte de l'accueil : le calendrier (.ics) et la fiche de la semaine
(une page HTML autonome, prête à imprimer)."""

from __future__ import annotations

from collections.abc import Sequence
from html import escape

import pandas as pd

from tresor.config import NEW_YORK_TZ

DISCLAIMER = "Statistical forecasts for information only. Not investment advice."


def _ics_text(text: str) -> str:
    for char, code in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
        text = text.replace(char, code)
    return text


def _fold(line: str) -> str:
    """Lignes de 75 octets au plus, suite précédée d'une espace (RFC 5545)."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > 73:
            parts.append(current)
            current = ""
        current += char
    return "\r\n ".join([*parts, current])


def close_moment(day: pd.Timestamp, time: object) -> pd.Timestamp | None:
    """Heure limite des offres (« 01:00 PM », New York) en UTC ; None si elle n'est pas publiée."""
    text = "" if time is None or pd.isna(time) else str(time).strip()
    if not text:
        return None
    try:
        moment = pd.Timestamp(f"{pd.Timestamp(day):%Y-%m-%d} {text}")
    except ValueError:
        return None
    return moment.tz_localize(NEW_YORK_TZ).tz_convert("UTC")


def calendar(events: Sequence[dict], now: pd.Timestamp, url: str) -> bytes:
    """Agenda des enchères : `events` = cusip, day, time, title, text. Sans heure publiée,
    l'événement occupe la journée."""
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CoverCast//Treasury auctions//EN",
        "CALSCALE:GREGORIAN", "X-WR-CALNAME:US Treasury auctions",
    ]  # fmt: skip
    for event in events:
        day = pd.Timestamp(event["day"])
        close = close_moment(day, event.get("time"))
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event['cusip']}-{day:%Y%m%d}@covercast",
            f"DTSTAMP:{now:%Y%m%dT%H%M%SZ}",
        ]
        if close is None:
            lines += [
                f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                f"DTEND;VALUE=DATE:{day + pd.Timedelta(days=1):%Y%m%d}",
            ]
        else:
            start = close - pd.Timedelta(minutes=30)
            lines += [f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{close:%Y%m%dT%H%M%SZ}"]
        lines += [
            f"SUMMARY:{_ics_text(event['title'])}",
            f"DESCRIPTION:{_ics_text(event['text'])}",
            f"URL:{url}",
            "END:VEVENT",
        ]
    return ("\r\n".join(map(_fold, [*lines, "END:VCALENDAR"])) + "\r\n").encode()


BRIEF_CSS = """
body{font:14px/1.5 Inter,system-ui,-apple-system,'Segoe UI',sans-serif;color:#111827;
 max-width:820px;margin:32px auto;padding:0 20px}
h1{font-size:24px;margin:0}h2{font-size:15px;margin:28px 0 6px}
p{margin:4px 0;color:#4B5563}table{width:100%;border-collapse:collapse}
th{font-size:12px;color:#5B6472;font-weight:600}td,th{padding:7px 8px;text-align:left;
 border-bottom:1px solid #E2E5EA}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
footer{margin-top:28px;font-size:12px;color:#5B6472}
@media print{body{margin:0}tr{break-inside:avoid}}
"""


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]], numbers: set[int]) -> str:
    def line(tag: str, cells: Sequence[str]) -> str:
        return "<tr>" + "".join(
            f'<{tag}{" class=n" if i in numbers else ""}>{escape(str(cell))}</{tag}>'
            for i, cell in enumerate(cells)
        ) + "</tr>"  # fmt: skip

    return f"<table>{line('th', headers)}{''.join(line('td', row) for row in rows)}</table>"


def brief(
    date: str,
    updated: str,
    upcoming: Sequence[Sequence[str]],
    results: Sequence[Sequence[str]],
    score: str,
    url: str,
) -> bytes:
    """La fiche de la semaine : enchères à venir, derniers résultats, score en direct."""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>CoverCast brief, {escape(date)}</title><style>{BRIEF_CSS}</style></head><body>"
        f"<h1>US Treasury auctions</h1><p>CoverCast brief, {escape(date)}. Data updated"
        f" {escape(updated)}.</p>"
        "<h2>Coming up</h2>"
        + _table(
            ["Date", "Auction", "Size", "Forecast", "Usual", "Likely range", "Chance"],
            upcoming,
            {3, 4, 5},
        )  # fmt: skip
        + "<h2>Latest results</h2>"
        + _table(
            ["Date", "Auction", "Result", "Forecast", "Usual", "Demand grade"], results, {2, 3, 4}
        )  # fmt: skip
        + f"<p>{escape(score)}</p>"
        "<footer>Bid-to-cover: dollars bid per dollar sold. Usual: average of the last 3 auctions"
        f" of the same maturity. {DISCLAIMER} {escape(url)}</footer></body></html>"
    ).encode()
