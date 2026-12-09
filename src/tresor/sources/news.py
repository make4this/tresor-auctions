"""Trois indices tirés de l'actualité, quotidiens, publics, gratuits et sans clé.

- **Incertitude de politique économique** (Baker, Bloom et Davis, policyuncertainty.com) : part
  des articles de quelque 1 500 journaux américains qui parlent à la fois d'économie, de
  politique et d'incertitude. Mis en ligne le lendemain.
- **Sentiment de la presse** (Fed de San Francisco, Shapiro, Sudhof et Wilson) : ton positif ou
  négatif des articles économiques de 24 grands journaux, moyenne pondérée sur un peu plus d'un
  mois. Mis à jour une fois par semaine, le lundi.
- **Risque géopolitique** (Caldara et Iacoviello, Fed) : part des articles de 10 journaux qui
  parlent de guerre, de terrorisme ou de tensions militaires. Mis à jour chaque semaine.

Limite commune : ces indices comptent des articles dans des archives de presse qui s'enrichissent
encore un peu après coup, et aucune version d'époque n'est archivée. Les valeurs passées peuvent
donc différer légèrement de celles publiées à l'époque. Les dates de publication, elles, sont
fixées de façon prudente (voir tresor.clean.market).
"""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

import httpx
import pandas as pd

from tresor.config import HISTORY_START
from tresor.sources.raw import RawDataError

EPU_URL = "https://www.policyuncertainty.com/media/All_Daily_Policy_Data.csv"
SENTIMENT_URL = "https://www.frbsf.org/wp-content/uploads/news_sentiment_data.xlsx"
GPR_URL = "https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xls"

COLUMNS = ("date", "value")
EXCEL_EPOCH = pd.Timestamp("1899-12-30")  # jour 0 des dates Excel
XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
CELL_COLUMN = re.compile(r"^([A-Z]+)")


def _keep_recent(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    if frame.empty:
        raise RawDataError(f"{name} : aucune ligne de données")
    frame = frame.dropna().sort_values("date")
    out = frame.assign(date=frame["date"].dt.strftime("%Y-%m-%d"), value=frame["value"].astype(str))
    return out[out["date"] >= HISTORY_START.isoformat()].reset_index(drop=True)[list(COLUMNS)]


def parse_epu(text: str) -> pd.DataFrame:
    """CSV « day,month,year,daily_policy_index »."""
    table = pd.read_csv(io.StringIO(text))
    expected = {"day", "month", "year", "daily_policy_index"}
    if not expected <= set(table.columns):
        raise RawDataError(f"incertitude politique : colonnes attendues {sorted(expected)}")
    dates = pd.to_datetime(table[["year", "month", "day"]], errors="coerce")
    values = pd.to_numeric(table["daily_policy_index"], errors="coerce")
    return _keep_recent(pd.DataFrame({"date": dates, "value": values}), "incertitude politique")


def _xlsx_sheet(content: bytes, sheet: str) -> list[dict[str, str]]:
    """Lit une feuille .xlsx sans dépendance : une liste de lignes {colonne: texte}.

    Un .xlsx est une archive zip de fichiers XML : le classeur nomme les feuilles, les textes
    sont rangés à part (sharedStrings) et chaque cellule de type « s » y renvoie par son rang.
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as error:
        raise RawDataError(
            "sentiment de la presse : la réponse n'est pas un fichier .xlsx"
        ) from error
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    names = [node.get("name") for node in workbook.iter(f"{XLSX}sheet")]
    if sheet not in names:
        raise RawDataError(f"sentiment de la presse : feuille « {sheet} » absente ({names})")
    path = f"xl/worksheets/sheet{names.index(sheet) + 1}.xml"
    strings: list[str] = []
    if "xl/sharedStrings.xml" in archive.namelist():
        shared = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        strings = ["".join(t.text or "" for t in item.iter(f"{XLSX}t")) for item in shared]
    rows = []
    for row in ElementTree.fromstring(archive.read(path)).iter(f"{XLSX}row"):
        cells = {}
        for cell in row.iter(f"{XLSX}c"):
            value = cell.find(f"{XLSX}v")
            if value is None or value.text is None:
                continue
            text = strings[int(value.text)] if cell.get("t") == "s" else value.text
            cells[CELL_COLUMN.match(cell.get("r", "")).group(1)] = text
        rows.append(cells)
    return rows


def parse_sentiment(content: bytes) -> pd.DataFrame:
    """Feuille « Data » : date (nombre de jours Excel) en A, indice en B, en-tête en ligne 1."""
    rows = _xlsx_sheet(content, "Data")
    if not rows or "date" not in rows[0].get("A", "").lower():
        raise RawDataError("sentiment de la presse : en-tête « date » absent de la feuille Data")
    days = pd.to_numeric(pd.Series([row.get("A") for row in rows[1:]]), errors="coerce")
    values = pd.to_numeric(pd.Series([row.get("B") for row in rows[1:]]), errors="coerce")
    dates = EXCEL_EPOCH + pd.to_timedelta(days, unit="D")
    return _keep_recent(pd.DataFrame({"date": dates, "value": values}), "sentiment de la presse")


def parse_gpr(content: bytes) -> pd.DataFrame:
    """Fichier .xls : colonnes DAY (AAAAMMJJ) et GPRD (indice du jour)."""
    import warnings

    with warnings.catch_warnings():  # pandas annonce l'abandon futur du moteur xlrd
        warnings.simplefilter("ignore")
        table = pd.read_excel(io.BytesIO(content), engine="xlrd")
    if not {"DAY", "GPRD"} <= set(table.columns):
        raise RawDataError("risque géopolitique : colonnes DAY et GPRD attendues")
    dates = pd.to_datetime(
        table["DAY"].astype("Int64").astype(str), format="%Y%m%d", errors="coerce"
    )
    values = pd.to_numeric(table["GPRD"], errors="coerce")
    return _keep_recent(pd.DataFrame({"date": dates, "value": values}), "risque géopolitique")


def _download(url: str, client: httpx.Client) -> bytes:
    response = client.get(url, follow_redirects=True)
    response.raise_for_status()
    return response.content


def fetch_epu(client: httpx.Client) -> pd.DataFrame:
    return parse_epu(_download(EPU_URL, client).decode("utf-8-sig"))


def fetch_sentiment(client: httpx.Client) -> pd.DataFrame:
    return parse_sentiment(_download(SENTIMENT_URL, client))


def fetch_gpr(client: httpx.Client) -> pd.DataFrame:
    content = _download(GPR_URL, client)
    if content[:4] != b"\xd0\xcf\x11\xe0":  # signature d'un fichier Excel .xls
        raise RawDataError("risque géopolitique : la réponse n'est pas un fichier Excel")
    return parse_gpr(content)
