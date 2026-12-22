"""Données de la salle des ventes (« Auction Arena »), préparées sans Streamlit (testables).

Une adjudication du Trésor est une enchère sous pli scellé : pas de commissaire-priseur ni de
paddles. La salle est donc une **reconstitution** (replay) d'une adjudication passée, ou la
présentation d'une adjudication à venir avec la prévision du modèle. Ce qui est réel et ce qui
est illustratif est séparé ici, et dit à l'écran :

- réel : montant offert, total des offres, bid-to-cover, taux retenu (high yield ou taux
  d'escompte), répartition des titres entre catégories d'acheteurs, prévisions du modèle et
  leurs fourchettes (faites avant l'enchère : journal du soir ou backtest) ;
- illustratif : l'ordre, l'heure et la taille de chaque offre levée par un paddle (le Trésor ne
  les publie pas). Leur somme égale exactement le total réel des offres.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tresor import app_data as ad
from tresor import intervals as iv
from tresor import models as md

PADDLES = (14, 27, 33, 48, 52, 71)  # numéros des six enchérisseurs de la salle
BID_COUNT = 14  # nombre d'offres levées pendant une reconstitution
WINDOW_SECONDS = 300  # les cinq dernières minutes avant la clôture
# Clôture des offres compétitives (heure de New York) : 11 h 30 pour les bills, 13 h sinon.
CLOSE = {"bill": "11:30", "nominal_coupon": "13:00"}
CLASSES = (
    ("indirect", "Indirect bidders", "foreign central banks and funds, bidding through dealers"),
    ("direct", "Direct bidders", "institutions bidding for their own account"),
    ("dealer", "Primary dealers", "banks obliged to bid at every auction"),
)
LIVE, BACKTEST = "live", "backtest"
SOURCE_TEXT = {
    LIVE: "Forecast recorded the evening before the auction (live record, never changed).",
    BACKTEST: "Out-of-sample forecast: the model had been trained on earlier quarters only.",
}


def _wide(frame: pd.DataFrame, value: str, keys: list[str]) -> pd.DataFrame:
    """Une colonne par mesure (btc, dealer_share, …) pour la colonne `value`."""
    table = frame.pivot_table(index=keys, columns="target", values=value, aggfunc="first")
    table.columns = [f"{value}_{target}" for target in table.columns]
    return table.reset_index()


def realised_lots(
    auctions: pd.DataFrame, backtest: pd.DataFrame, tracking: pd.DataFrame
) -> pd.DataFrame:
    """Adjudications passées rejouables : celles qui ont une prévision faite avant l'enchère.

    Une ligne par adjudication, la plus récente d'abord, avec le résultat réel, la prévision de
    la moyenne des 5 modèles (bid-to-cover, parts des dealers et des indirects), la fourchette
    du bid-to-cover et le niveau habituel. Le journal du soir (`LIVE`) prime sur le backtest.
    """
    keys = ["cusip", "auction_date"]
    live = tracking[(tracking["model"] == md.ENSEMBLE) & (tracking["status"] == "realisee")]
    parts = []
    if not live.empty:
        wide = _wide(live.rename(columns={"pred": "prediction"}), "prediction", keys)
        mean3 = live[live["target"] == "btc"][[*keys, "bench_mean3"]].rename(
            columns={"bench_mean3": "mean3"}
        )
        ranges = ad.live_ranges(tracking, backtest)[[*keys, "low", "high"]]
        parts.append(
            wide.merge(mean3, on=keys, how="left")
            .merge(ranges, on=keys, how="left")
            .assign(source=LIVE)
        )
    tested = backtest[(backtest["model"] == md.ENSEMBLE) & (backtest["feature_set"] == "toutes")]
    if not tested.empty:
        wide = _wide(tested, "prediction", keys)
        mean3 = tested[tested["target"] == "btc"][[*keys, "mean3"]]
        ranges = iv.backtest_ranges(backtest)[[*keys, "low", "high"]]
        parts.append(
            wide.merge(mean3, on=keys, how="left")
            .merge(ranges, on=keys, how="left")
            .assign(source=BACKTEST)
        )
    if not parts:
        return pd.DataFrame()
    forecasts = pd.concat(parts, ignore_index=True).astype({"cusip": "string"})
    forecasts["auction_date"] = pd.to_datetime(forecasts["auction_date"])
    forecasts = forecasts.dropna(subset=["prediction_btc"])
    forecasts = forecasts.drop_duplicates(keys, keep="first")  # le direct d'abord
    facts = auctions.astype({"cusip": "string"}).dropna(subset=["btc", "total_tendered"])
    facts = facts[facts["family"].isin(ad.FAMILY_LABELS)]
    columns = [
        *keys, "family", "maturity_bucket", "reopening", "offering_amt", "total_tendered",
        "total_accepted", "btc", "high_yield", "high_discnt_rate", "dealer_share",
        "direct_share", "indirect_share",
    ]  # fmt: skip
    lots = facts[columns].merge(forecasts, on=keys, how="inner")
    lots["rate"] = lots["high_yield"].where(lots["family"] != "bill", lots["high_discnt_rate"])
    return lots.sort_values(["auction_date", "cusip"], ascending=False, ignore_index=True)


def lot_title(row: pd.Series) -> str:
    """« 30-year bond (reopening) », « 13-week bill »."""
    kind = "bill" if row["family"] == "bill" else (
        "bond" if ad.MATURITY_ORDER.index(row["maturity_bucket"]) >= 5 else "note"
    )  # fmt: skip
    title = ad.auction_title(row["maturity_bucket"], row["family"], row.get("reopening", False))
    base, _, rest = title.partition(" (")
    return f"{base} {kind}" + (f" ({rest}" if rest else "")


def bid_script(
    total_tendered: float, btc: float, seed: int, count: int = BID_COUNT
) -> list[dict[str, float | int]]:
    """Suite illustrative d'offres levées dans la salle, dont la somme égale le total réel.

    Chaque offre : paddle, montant, total cumulé, couverture cumulée (total ÷ montant servi, de
    sorte que la dernière égale le bid-to-cover publié) et secondes avant la clôture. Les offres
    arrivent surtout à la fin, comme dans une vraie adjudication.
    """
    rng = np.random.default_rng(seed)
    shares = rng.dirichlet(np.full(count, 3.0))  # des offres de tailles comparables
    amounts = shares * total_tendered
    amounts[-1] = total_tendered - amounts[:-1].sum()  # somme exacte malgré les arrondis
    seconds = np.sort(rng.beta(2.6, 1.0, size=count))[::-1]  # surtout près de la clôture
    before_close = np.round((1 - seconds) * WINDOW_SECONDS + 2, 1)
    before_close = np.sort(before_close)[::-1]
    awarded = total_tendered / btc
    paddles = rng.choice(PADDLES, size=count)
    for i in range(1, count):  # jamais deux fois de suite le même paddle
        if paddles[i] == paddles[i - 1]:
            paddles[i] = PADDLES[(PADDLES.index(int(paddles[i])) + 1) % len(PADDLES)]
    script, total = [], 0.0
    for paddle, amount, left in zip(paddles, amounts, before_close, strict=True):
        total += float(amount)
        script.append(
            {
                "paddle": int(paddle),
                "amount": float(amount),
                "total": total,
                "cover": total / awarded,
                "before_close": float(left),
            }
        )
    script[-1]["total"] = float(total_tendered)
    script[-1]["cover"] = float(btc)
    return script


def _number(value: object) -> float | None:
    return None if value is None or pd.isna(value) else float(value)


def lot_payload(row: pd.Series, seed: int) -> dict[str, object]:
    """Tout ce que la salle affiche pour une adjudication passée (format JSON)."""
    family = row["family"]
    return {
        "mode": "replay",
        "title": lot_title(row),
        "family": family,
        "family_label": ad.FAMILY_LABELS[family],
        "date": f"{row['auction_date']:%a, %b} {row['auction_date'].day}, {row['auction_date']:%Y}",
        "iso": f"{row['auction_date']:%Y-%m-%d}",
        "cusip": str(row["cusip"]),
        "close": CLOSE[family],
        "offering": _number(row["offering_amt"]),
        "rate": _number(row["rate"]),
        "rate_label": "High discount rate" if family == "bill" else "High yield",
        "actual": {
            "btc": float(row["btc"]),
            "dealer": _number(row["dealer_share"]),
            "direct": _number(row["direct_share"]),
            "indirect": _number(row["indirect_share"]),
        },
        "model": {
            "btc": _number(row["prediction_btc"]),
            "low": _number(row["low"]),
            "high": _number(row["high"]),
            "dealer": _number(row.get("prediction_dealer_share")),
            "indirect": _number(row.get("prediction_indirect_share")),
            "source": SOURCE_TEXT[row["source"]],
            "live": row["source"] == LIVE,
        },
        "usual": _number(row["mean3"]),
        "bids": bid_script(float(row["total_tendered"]), float(row["btc"]), seed),
        "paddles": list(PADDLES),
        "classes": [{"key": k, "label": label, "note": note} for k, label, note in CLASSES],
    }


def preview_payload(row: pd.Series) -> dict[str, object]:
    """Une adjudication à venir : présentée avec la prévision, sans offres (rien n'a eu lieu)."""
    family = row["family"]
    day = pd.Timestamp(row["auction_date"])
    chance = row.get("chance_below", float("nan"))
    return {
        "mode": "preview",
        "title": lot_title(row),
        "family": family,
        "family_label": ad.FAMILY_LABELS[family],
        "date": f"{day:%a, %b} {day.day}, {day:%Y}",
        "iso": f"{day:%Y-%m-%d}",  # pour le compte à rebours jusqu'à la clôture
        "cusip": str(row["cusip"]),
        "close": CLOSE[family],
        "offering": _number(row["offering_amt"]),
        "offering_estimated": bool(row.get("offering_estimated", False)),
        "model": {
            "btc": _number(row["pred_btc"]),
            "low": _number(row.get("low_btc")),
            "high": _number(row.get("high_btc")),
            "dealer": _number(row.get("pred_dealer_share")),
            "indirect": _number(row.get("pred_indirect_share")),
            "source": "Forecast from the latest evening run, using only data public before the"
            " auction.",
            "live": True,
        },
        "usual": _number(row["bench_mean3_btc"]),
        "chance": ad.chance_words(chance)[1] if pd.notna(chance) else "",
        "paddles": list(PADDLES),
        "classes": [{"key": k, "label": label, "note": note} for k, label, note in CLASSES],
    }
