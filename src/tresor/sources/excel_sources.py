"""Deux sources en fichiers Excel (.xls) : la prime de terme ACM et la répartition des
acheteurs par catégorie aux enchères du Trésor.

- **Prime de terme ACM** (Fed de New York, modèle d'Adrian, Crump et Moench) : la compensation
  exigée pour détenir de la dette longue plutôt que de renouveler de la dette courte, de 1 à
  10 ans, chaque jour depuis 1961. Limite : le modèle est réestimé sur tout l'historique à
  chaque mise à jour, sans archive des versions ; les valeurs passées intègrent donc un peu
  d'information postérieure.
- **Répartition des acheteurs** (Trésor américain, « investor class auction allotments ») :
  pour chaque émission, les montants alloués à la Fed, aux banques, aux particuliers, aux
  dealers, aux fonds de pension, aux fonds d'investissement et aux étrangers. Deux fichiers
  cumulés depuis octobre 2009 (coupons, bills), dont le nom change à chaque mise à jour : on le
  lit sur la page du Trésor.
"""

from __future__ import annotations

import io
import re
import warnings

import httpx
import pandas as pd

from tresor.http import fetch_text
from tresor.sources.raw import RawDataError

ACM_URL = (
    "https://www.newyorkfed.org/medialibrary/media/research/data_indicators/ACMTermPremium.xls"
)
ACM_SHEET = "ACM Daily"
ACM_COLUMNS = ("DATE", *(f"ACMTP{m:02d}" for m in range(1, 11)))

ALLOTMENTS_PAGE = "https://home.treasury.gov/data/investor-class-auction-allotments"
ALLOTMENTS_HOST = "https://home.treasury.gov"
# Liens sans guillemets sur la page : href=/system/files/276/November-23_2026-IC-Coupons.xls
ALLOTMENT_LINK = re.compile(r"""href=["']?([^"'\s>]*IC-(Coupons|Bills)\.xls)""")
ALLOTMENT_COLUMNS = (
    "issue_date",
    "security",
    "cusip",
    "total",
    "soma",
    "depository",
    "individuals",
    "dealers",
    "pension",
    "funds",
    "foreign",
    "other",
    "kind",
)


def _read_xls(content: bytes, **options: object) -> pd.DataFrame:
    with warnings.catch_warnings():  # pandas annonce l'abandon futur du moteur xlrd
        warnings.simplefilter("ignore")
        return pd.read_excel(io.BytesIO(content), engine="xlrd", **options)


def _download(url: str, client: httpx.Client) -> bytes:
    response = client.get(url)
    response.raise_for_status()
    if response.content[:4] != b"\xd0\xcf\x11\xe0":  # signature d'un fichier Excel .xls
        raise RawDataError(f"{url} : la réponse n'est pas un fichier Excel")
    return response.content


def parse_acm(content: bytes) -> pd.DataFrame:
    """Feuille quotidienne : DATE (« 03-Dec-2026 ») et primes de terme ACMTP01 à ACMTP10."""
    frame = _read_xls(content, sheet_name=ACM_SHEET)
    missing = sorted(set(ACM_COLUMNS) - set(frame.columns))
    if missing:
        raise RawDataError(f"prime de terme ACM : colonnes absentes {missing}")
    frame = frame[list(ACM_COLUMNS)]
    dates = pd.to_datetime(frame["DATE"], format="%d-%b-%Y")
    out = frame.assign(DATE=dates.dt.strftime("%Y-%m-%d")).astype(str)
    return out[out["DATE"] >= "2000-01-01"].reset_index(drop=True)


def fetch_acm(client: httpx.Client) -> pd.DataFrame:
    return parse_acm(_download(ACM_URL, client))


def allotment_links(page: str) -> dict[str, str]:
    """Adresses des deux fichiers récents (« Coupons », « Bills ») lues sur la page."""
    links = {}
    for path, kind in ALLOTMENT_LINK.findall(page):
        path = re.sub(r"/{2,}", "/", path)
        links.setdefault(kind.lower(), path if path.startswith("http") else ALLOTMENTS_HOST + path)
    if set(links) != {"coupons", "bills"}:
        raise RawDataError(f"page des allocations : fichiers trouvés {sorted(links)}")
    return links


def parse_allotments(content: bytes, kind: str) -> pd.DataFrame:
    """Un fichier cumulé : quelques lignes de titre, puis une ligne par émission.

    Les colonnes sont prises par position (les en-têtes contiennent des retours à la ligne) et
    contrôlées : 13 colonnes, de la date d'émission à « Other ».
    """
    table = _read_xls(content, sheet_name=0, header=None)
    header = next(
        (i for i, row in table.iterrows() if str(row.iloc[0]).strip().startswith("Issue")), None
    )
    if header is None or table.shape[1] < 14:
        raise RawDataError(f"allocations {kind} : en-tête « Issue date » introuvable")
    body = table.iloc[header + 1 :, [0, 1, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13]].copy()
    body.columns = list(ALLOTMENT_COLUMNS[:-1])
    dates = pd.to_datetime(body["issue_date"], errors="coerce")
    body = body[dates.notna()].assign(issue_date=dates[dates.notna()].dt.strftime("%Y-%m-%d"))
    if body.empty:
        raise RawDataError(f"allocations {kind} : aucune émission lue")
    return body.assign(kind=kind).astype(str).reset_index(drop=True)


def fetch_allotments(client: httpx.Client) -> pd.DataFrame:
    links = allotment_links(fetch_text(ALLOTMENTS_PAGE, client=client))
    frames = [parse_allotments(_download(url, client), kind) for kind, url in links.items()]
    return pd.concat(frames, ignore_index=True)
