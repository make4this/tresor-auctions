"""Données de l'application, préparées sans Streamlit (donc testables).

Chaque fonction prend des tables déjà lues et renvoie une table prête à afficher. Les textes
affichés sont en anglais (application en ligne) ; les commentaires restent en français.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from tresor import features as ft
from tresor import intervals as iv
from tresor import models as md
from tresor.config import MODEL_SAMPLE_START, SIGNAL_THRESHOLD
from tresor.formats import en

SAMPLE_START = pd.Timestamp(MODEL_SAMPLE_START)

MATURITY_LABELS = {
    "2Y": "2-year",
    "3Y": "3-year",
    "5Y": "5-year",
    "7Y": "7-year",
    "10Y": "10-year",
    "20Y": "20-year",
    "30Y": "30-year",
    "4W": "4-week",
    "6W": "6-week",
    "8W": "8-week",
    "13W": "13-week",
    "17W": "17-week",
    "26W": "26-week",
    "52W": "52-week",
}
MATURITY_ORDER = list(MATURITY_LABELS)
FAMILY_LABELS = {"nominal_coupon": "Notes & bonds", "bill": "Bills"}
TARGET_LABELS = {
    "btc": "Bid-to-cover",
    "dealer_share": "Dealer share",
    "indirect_share": "Indirect share",
    "tail_bp": "Tail",
}
SHORT_TARGETS = {
    "btc": "bid-to-cover",
    "dealer_share": "dealer share",
    "indirect_share": "indirect share",
    "tail_bp": "tail",
}
WEAK, STRONG, NORMAL = "weaker", "stronger", "normal"
SOURCE_LABELS = {
    "fiscaldata_auctions": "Fiscal Data: auction results",
    "treasurydirect_recent": "TreasuryDirect: recent results",
    "treasurydirect_upcoming": "TreasuryDirect: auction calendar",
    "treasury_yield_curve": "Treasury.gov: yield curve",
    "treasury_bill_rates": "Treasury.gov: bill rates",
    "cboe_vix": "Cboe: VIX",
    "fiscaldata_debt": "Fiscal Data: public debt",
    "fiscaldata_cash_balance": "Fiscal Data: Treasury cash balance",
    "nyfed_dealer_positions": "New York Fed: dealer positions",
    "cftc_positions": "CFTC: futures positioning",
    "fred_series": "FRED: macro series",
    "fred_release_dates": "FRED: inflation and jobs release dates",
    "bundesbank_bund_yield": "Bundesbank: German 10-year yield",
    "mof_jgb_yield": "Japan Ministry of Finance: 10-year yield",
    "cboe_vxtlt": "Cboe: Treasury volatility (VXTLT)",
    "nyfed_acm_term_premium": "New York Fed: ACM term premium",
    "treasury_investor_class": "Treasury: allotments by investor class",
    "news_policy_uncertainty": "News: economic policy uncertainty (Baker, Bloom & Davis)",
    "frbsf_news_sentiment": "News: San Francisco Fed news sentiment",
    "news_geopolitical_risk": "News: geopolitical risk (Caldara & Iacoviello)",
}
# Noms des lignes reçues dans le rapport de nettoyage des enchères.
INPUT_LABELS = {
    "fiscaldata": "Fiscal Data",
    "treasurydirect": "TreasuryDirect (recent)",
    "treasurydirect_upcoming": "TreasuryDirect (calendar)",
}
EXCLUSION_LABELS = {
    "type_inconnu": "Unknown security type",
    "petite_emission_hors_calendrier": "Small off-calendar issue (under $1bn)",
    "passee_sans_resultat": "Past date without a result",
    "future_hors_calendrier": "Future date missing from the calendar",
}
MODEL_LABELS = {
    "ridge": "Ridge",
    "lasso": "Lasso",
    "elasticnet": "ElasticNet",
    "random_forest": "Random Forest",
    "lightgbm": "LightGBM",
    "moyenne_5": "5-model average",
    "ridge_ecart": "Ridge (gap)",
    "lasso_ecart": "Lasso (gap)",
    "elasticnet_ecart": "ElasticNet (gap)",
    "constante": "Constant",
    "naive": "Naive (last auction)",
}
FEATURE_LABELS = {
    "maturity_years": "Maturity (years)",
    "is_reopening": "Reopening",
    "log_offering": "Offering size (log)",
    "offering_change": "Change in offering size",
    "days_since_previous": "Days since previous auction",
    "weekday": "Day of the week",
    "refunding_month": "Refunding month",
    "days_to_quarter_end": "Days to quarter end",
    "is_quarter_end": "Quarter end",
    "recent_relative_btc": "Recent demand (same family)",
    "slope_10y_2y": "10y − 2y slope",
    "rate_3m": "3-month rate",
    "vix": "VIX",
    "vix_chg_5d": "VIX, 5-day change",
    "dollar_chg_20d": "Dollar, 20-day change",
    "credit_spread_baa": "Baa credit spread",
    "breakeven_10y": "10-year breakeven inflation",
    "rate_level": "Yield of the maturity",
    "rate_chg_5d": "Yield, 5-day change",
    "rate_chg_20d": "Yield, 20-day change",
    "rate_vol_20d": "Yield volatility, 20 days",
    "debt_chg_30d": "Public debt, 30-day change",
    "tga_chg_4w_bn": "Treasury cash, 4-week change",
    "rrp_chg_4w_bn": "Reverse repo, 4-week change",
    "fed_assets_chg_13w": "Fed balance sheet, 13-week change",
    "dealer_total_z52": "Dealer positions, total (normalised)",
    "dealer_net_z52": "Dealer positions, same maturity (normalised)",
    "dealer_net_chg_4w_bn": "Dealer positions, same maturity, 4-week change",
    "cftc_am_net_z52": "Asset managers (CFTC)",
    "cftc_lev_net_z52": "Leveraged funds (CFTC)",
    "foreign_custody_chg_4w": "Foreign central banks' Treasuries at the Fed, 4-week change",
    "foreign_custody_chg_13w": "Foreign central banks' Treasuries at the Fed, 13-week change",
    "days_to_fomc": "Days to the next Fed decision",
    "days_since_fomc": "Days since the last Fed decision",
    "days_to_cpi": "Days to the next inflation (CPI) release",
    "days_to_jobs": "Days to the next jobs report",
    "bund_10y_chg_20d": "German 10-year yield, 20-day change",
    "jgb_10y_chg_20d": "Japanese 10-year yield, 20-day change",
    "us_bund_spread_10y": "US minus German 10-year yield",
    "fly_z1y": "Yield vs neighbouring maturities (1-year z-score)",
    "fly_chg_5d": "Yield vs neighbouring maturities, 5-day change",
    "rate_chg_since_announce": "Yield change since the auction was announced",
    "recent_indirect_surprise": "Recent indirect share surprises (same family)",
    "recent_dealer_surprise": "Recent dealer share surprises (same family)",
    "size_vs_1y": "Size vs the past year's average (log)",
    "rate_pct_1y": "Yield within its 1-year range (0 = low, 1 = high)",
    "vxtlt": "Treasury volatility (VXTLT)",
    "vxtlt_chg_5d": "Treasury volatility (VXTLT), 5-day change",
    "acm_tp": "ACM term premium of the maturity (New York Fed)",
    "acm_tp_chg_20d": "ACM term premium, 20-day change",
    "ic_funds_share": "Investment funds' share at the last published auction of the maturity",
    "ic_foreign_share": "Foreign share at the last published auction of the maturity",
    "bid_dispersion_lag1": "Bid dispersion at the last auction (high − median, bp)",
    "bid_dispersion_mean3": "Bid dispersion, average of the last 3 auctions (bp)",
    "news_epu_z1y": "News: economic policy uncertainty, 7-day average vs the past year (z-score)",
    "news_gpr_z1y": "News: geopolitical risk, 7-day average vs the past year (z-score)",
    "news_sentiment": "News: tone of economic news (San Francisco Fed, below 0 = negative)",
    "news_sentiment_chg_30d": "News: change in the tone of economic news over 30 days",
}
LAG_LABELS = {
    "lag1": "last auction",
    "lag2": "second-to-last auction",
    "lag3": "third-to-last auction",
    "mean3": "average of last 3",
}
RULE_LABELS = {
    "strategie": "Strategy (5-model average)",
    "toujours_vendeur": "Always short",
    "information_parfaite": "Perfect foresight (impossible in practice)",
}
SURPRISE_LABELS = {
    "part_des_dealers": "Dealer share surprise (actual − average of last 3)",
    "bid_to_cover": "Bid-to-cover surprise (actual − average of last 3)",
}
# Crises du plafond de la dette, visibles sur les bills courts.
DEBT_CEILING = {"Oct 2015": "2015-10-15", "Oct 2021": "2021-10-01", "May 2023": "2023-05-15"}


def feature_label(name: str) -> str:
    """Nom lisible d'une variable, en anglais."""
    if name in FEATURE_LABELS:
        return FEATURE_LABELS[name]
    target, _, kind = name.rpartition("_")
    if target in TARGET_LABELS and kind in LAG_LABELS:
        return f"{TARGET_LABELS[target]} ({LAG_LABELS[kind]})"
    return name


def format_target(value: float, target: str, sign: bool = False) -> str:
    """Valeur d'une cible dans son unité : bid-to-cover à 2 décimales, parts en %, tail en pb."""
    if target in ("dealer_share", "indirect_share"):
        return en(value * 100, 1, sign=sign, suffix="%")
    if target == "tail_bp":
        return en(value, 1, sign=True, suffix=" bp")
    return en(value, 2, sign=sign)


def amount(value: float, estimated: bool = False) -> str:
    """Montant d'une enchère, en milliards de dollars : « $95bn »."""
    text = f"${en(value / 1e9, 0)}bn"
    return text + (" (est.)" if estimated else "")


def auction_title(bucket: str, family: str, reopening: bool) -> str:
    """« 10-year (reopening) ». Pour les bills, la réouverture n'apporte rien : non affichée."""
    label = MATURITY_LABELS.get(bucket, bucket)
    if family == "nominal_coupon" and bool(reopening):
        return f"{label} (reopening)"
    return label


def signal(gap: float, threshold: float = SIGNAL_THRESHOLD) -> str:
    """Signal sur l'écart non arrondi entre le bid-to-cover prévu et mean3.

    L'écart est d'abord arrondi à 10⁻⁹ : la règle « ≤ −0,08 » reste exacte malgré les erreurs
    d'arrondi des nombres à virgule (2,53 − 2,61 donne −0,08000000000000007).
    """
    if pd.isna(gap):
        return "–"
    gap = round(float(gap), 9)
    if gap <= -threshold:
        return WEAK
    if gap >= threshold:
        return STRONG
    return NORMAL


def _maturity_rank(buckets: pd.Series) -> pd.Series:
    order = {bucket: rank for rank, bucket in enumerate(MATURITY_ORDER)}
    return buckets.map(order).fillna(len(order))


def upcoming_table(
    log: pd.DataFrame,
    auctions: pd.DataFrame,
    today: pd.Timestamp,
    model: str = md.ENSEMBLE,
    widths: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Une ligne par enchère du jour ou à venir : prévisions de la moyenne des 5 et signal.

    Une enchère du jour dont le résultat est déjà publié n'est plus à venir : elle est retirée.
    Avec `widths` (intervals.current_widths), la fourchette du bid-to-cover : `low_btc` et
    `high_btc`. Les valeurs restent numériques ; le formatage est fait à l'affichage.
    """
    keys = {"cusip": "string", "auction_date": "datetime64[us]"}
    rows = log[(log["model"] == model) & (log["auction_date"] >= today)].astype(keys)
    completed = auctions["status"].eq("completed") & (auctions["auction_date"] == today)
    done = auctions.loc[completed, "cusip"].astype("string")
    rows = rows[~((rows["auction_date"] == today) & rows["cusip"].isin(done))]
    if rows.empty:
        return pd.DataFrame()
    wide = rows.pivot_table(
        index=["cusip", "auction_date", "family", "maturity_bucket"],
        columns="target",
        values=["pred", "bench_mean3"],
        aggfunc="first",
        dropna=False,  # garder une colonne même vide (première enchère d'une série sans mean3)
    )
    wide.columns = [f"{value}_{target}" for value, target in wide.columns]
    expected = [
        f"{value}_{target}" for value in ("pred", "bench_mean3") for target in TARGET_LABELS
    ]
    wide = wide.reindex(columns=expected).reset_index()
    wide = wide.dropna(subset=[f"pred_{target}" for target in TARGET_LABELS], how="all")
    extra = rows.groupby(["cusip", "auction_date"], as_index=False).agg(
        offering_amt=("offering_amt", "first"),
        offering_estimated=("offering_estimated", "max"),
        predicted_at=("predicted_at", "max"),
    )
    info = (
        auctions[["cusip", "auction_date", "reopening", "security_term"]]
        .astype(keys)
        .drop_duplicates(["cusip", "auction_date"])
    )
    table = wide.astype(keys).merge(extra, on=["cusip", "auction_date"])
    table = table.merge(info, on=["cusip", "auction_date"], how="left")
    table["title"] = [
        auction_title(bucket, family, reopening)
        for bucket, family, reopening in zip(
            table["maturity_bucket"], table["family"], table["reopening"].fillna(False), strict=True
        )
    ]
    table["gap_btc"] = table["pred_btc"] - table["bench_mean3_btc"]
    table["signal"] = table["gap_btc"].map(signal)
    if widths is not None and not widths.empty:
        table = iv.attach(table, widths, "pred_btc").rename(
            columns={"low": "low_btc", "high": "high_btc"}
        )
    table["rank"] = _maturity_rank(table["maturity_bucket"])
    return table.sort_values(["auction_date", "rank"], ignore_index=True).drop(columns="rank")


def signal_track_record(
    backtest: pd.DataFrame, threshold: float = SIGNAL_THRESHOLD
) -> pd.DataFrame:
    """Fiabilité passée du signal dans le backtest (moyenne des 5, bid-to-cover, 2014-2026).

    Pour chaque famille : à quelle fréquence chaque signal se déclenche, et dans quelle part des
    cas le bid-to-cover réel est ensuite du même côté de mean3 (d'un écart quelconque).
    """
    data = backtest[
        (backtest["model"] == md.ENSEMBLE)
        & (backtest["target"] == "btc")
        & (backtest["feature_set"] == "toutes")
    ].dropna(subset=["actual", "prediction", "mean3"])
    rows = []
    for family, part in data.groupby("family"):
        gap = (part["prediction"] - part["mean3"]).map(signal, threshold=threshold)
        below, above = part["actual"] < part["mean3"], part["actual"] > part["mean3"]
        weak, strong = gap == WEAK, gap == STRONG
        rows.append(
            {
                "family": family,
                "auctions": len(part),
                "weak_count": int(weak.sum()),
                "share_weak": weak.mean(),
                "weak_then_below": below[weak].mean() if weak.any() else np.nan,
                "strong_count": int(strong.sum()),
                "share_strong": strong.mean(),
                "strong_then_above": above[strong].mean() if strong.any() else np.nan,
                "base_rate_below": below.mean(),
                "base_rate_above": above.mean(),
            }
        )
    return pd.DataFrame(rows)


def auction_reading(row: pd.Series, threshold: float = SIGNAL_THRESHOLD) -> str:
    """Une phrase qui lit le signal d'une enchère : prévision, moyenne des 3 dernières, écart."""
    label = MATURITY_LABELS.get(row["maturity_bucket"], row["maturity_bucket"])
    if pd.isna(row["pred_btc"]) or pd.isna(row["bench_mean3_btc"]):
        return f"No forecast or no last-3 average yet for the {label}: no signal."
    gap = row["pred_btc"] - row["bench_mean3_btc"]
    verdict = signal(gap, threshold)
    start = (
        f"Forecast {en(row['pred_btc'], 2)} against {en(row['bench_mean3_btc'], 2)} on average"
        f" over the last 3 {label} auctions: a gap of {en(gap, 3, sign=True)}"
    )
    if verdict == NORMAL:
        return f"{start}, within ±{en(threshold, 2)}, so demand should be normal."
    limit = en(-threshold if verdict == WEAK else threshold, 2, sign=True)
    side = "below" if verdict == WEAK else "above"
    return f"{start}, at or {side} the {limit} threshold, so demand should be {verdict} than usual."


def signal_record_sentence(record: pd.DataFrame, family: str, verdict: str) -> str:
    """Ce que le signal a donné dans le backtest (2014-2026), pour la famille et le signal lus."""
    if verdict == NORMAL:
        return (
            "When the gap is this small the model makes no call: the result can land on either"
            " side of the usual level."
        )
    rows = record.set_index("family")
    if verdict not in (WEAK, STRONG) or family not in rows.index:
        return ""
    row = rows.loc[family]
    kind = "weak" if verdict == WEAK else "strong"
    side, base = ("below", "base_rate_below") if verdict == WEAK else ("above", "base_rate_above")
    cases = int(row[f"{kind}_count"])
    right = round(row[f"{kind}_then_{side}"] * cases)
    group, single = {
        "bill": ("bills", "bill"),
        "nominal_coupon": ("notes and bonds", "note and bond"),
    }[family]
    return (
        f"Track record in tests over 2014-2026: when the signal said {verdict} for {group}, the"
        f" bid-to-cover came in {side} the last-3 average in {en(right, 0)} of {en(cases, 0)} cases"
        f" ({en(right / cases * 100, 0)}%), against {en(row[base] * 100, 0)}% for all {single}"
        " auctions."
    )


def signal_record_table(record: pd.DataFrame) -> pd.DataFrame:
    """Le bilan du signal en lignes : famille, signal, nombre de cas, cas justes, part juste,
    et la même part pour toutes les enchères (ce que donnerait l'absence de signal)."""
    rows = []
    for item in record.itertuples():
        for verdict, kind, side in ((WEAK, "weak", "below"), (STRONG, "strong", "above")):
            cases = int(getattr(item, f"{kind}_count"))
            share = getattr(item, f"{kind}_then_{side}")
            rows.append(
                {
                    "family": item.family,
                    "signal": verdict,
                    "cases": cases,
                    "right": round(share * cases) if cases else 0,
                    "share": share,
                    "base": getattr(item, f"base_rate_{side}"),
                }
            )
    return pd.DataFrame(rows, columns=["family", "signal", "cases", "right", "share", "base"])


def live_summary(tracking: pd.DataFrame, model: str = md.ENSEMBLE) -> dict[str, int]:
    """Nombre d'enchères suivies, par statut (une enchère compte une fois)."""
    auctions = tracking[tracking["model"] == model].drop_duplicates(["cusip", "auction_date"])
    counts = auctions["status"].value_counts()
    return {
        "suivies": int(len(auctions)),
        "realisees": int(counts.get("realisee", 0)),
        "en_attente": int(counts.get("en_attente", 0)),
        "sans_resultat": int(counts.get("sans_resultat", 0)),
    }


def live_results(tracking: pd.DataFrame, target: str, model: str = md.ENSEMBLE) -> pd.DataFrame:
    """Prévisions réalisées pour une cible, avec le gain cumulé contre mean3.

    `gain` : somme cumulée de (réel − mean3)² − (réel − prévu)², rapportée à l'erreur totale
    de mean3, comme dans le backtest : la courbe finit au R² du suivi en direct.
    """
    done = tracking[
        (tracking["model"] == model)
        & (tracking["target"] == target)
        & (tracking["status"] == "realisee")
    ].dropna(subset=["actual", "bench_error", "error"])
    done = done.sort_values(["auction_date", "cusip"], kind="stable").reset_index(drop=True)
    reference = done["bench_error"] ** 2
    total = reference.sum()
    done["gain"] = (reference - done["error"] ** 2).cumsum() / total if total > 0 else np.nan
    return done


FORECAST, LAST3, TIE = "forecast", "last 3", "tie"


def closer(error: float, bench_error: float, decimals: int | None = None) -> str:
    """Qui est tombé le plus près du résultat : la prévision ou la moyenne des 3 dernières.

    Avec `decimals`, les erreurs sont comparées telles qu'affichées : deux erreurs écrites
    « +0.05 » donnent « tie », même si elles diffèrent de 0,0002.
    """
    mine, theirs = abs(error), abs(bench_error)
    if decimals is not None:
        mine, theirs = round(mine, decimals), round(theirs, decimals)
    if mine < theirs:
        return FORECAST
    if mine > theirs:
        return LAST3
    return TIE


def error_summary(series: pd.DataFrame) -> dict[str, float]:
    """Erreur absolue moyenne de la prévision et de mean3, sur les mêmes enchères (celles qui ont
    les deux), pour une série de `explorer_series`."""
    both = series.dropna(subset=["actual", "mean3", "prediction"])
    return {
        "auctions": len(series),
        "compared": len(both),
        "forecast": float((both["actual"] - both["prediction"]).abs().mean()),
        "last3": float((both["actual"] - both["mean3"]).abs().mean()),
    }


def cumulative_gain(
    backtest: pd.DataFrame, family: str, target: str, model: str = md.ENSEMBLE
) -> pd.DataFrame:
    """Gain cumulé du backtest contre mean3, en part de l'erreur totale de mean3."""
    data = backtest[
        (backtest["family"] == family)
        & (backtest["target"] == target)
        & (backtest["model"] == model)
        & (backtest["feature_set"] == "toutes")
    ].dropna(subset=["actual", "prediction", "mean3"])
    data = data.sort_values("auction_date", kind="stable")
    reference = (data["actual"] - data["mean3"]) ** 2
    gain = (reference - (data["actual"] - data["prediction"]) ** 2).cumsum() / reference.sum()
    return pd.DataFrame({"auction_date": data["auction_date"].to_numpy(), "gain": gain.to_numpy()})


def explorer_series(
    features: pd.DataFrame,
    backtest: pd.DataFrame,
    family: str,
    bucket: str,
    target: str,
    start: pd.Timestamp = SAMPLE_START,
) -> pd.DataFrame:
    """Historique d'une maturité depuis 2009 (l'échantillon des modèles) : valeur réelle,
    mean3 et prévision du backtest (moyenne des 5)."""
    history = features[
        (features["family"] == family)
        & (features["maturity_bucket"] == bucket)
        & (features["status"] == "completed")
        & (features["auction_date"] >= start)
    ][["cusip", "auction_date", target, f"{target}_mean3"]]
    history = history.rename(columns={target: "actual", f"{target}_mean3": "mean3"})
    history = history.dropna(subset=["actual"])
    predicted = backtest[
        (backtest["family"] == family)
        & (backtest["maturity_bucket"] == bucket)
        & (backtest["target"] == target)
        & (backtest["model"] == md.ENSEMBLE)
        & (backtest["feature_set"] == "toutes")
    ][["cusip", "auction_date", "prediction"]]
    keys = {"cusip": "string", "auction_date": "datetime64[us]"}
    return (
        history.astype(keys)
        .merge(predicted.astype(keys), on=["cusip", "auction_date"], how="left")
        .sort_values("auction_date", ignore_index=True)
    )


def quality_table(quality: dict[str, object]) -> pd.DataFrame:
    """Une ligne par source brute : statut, lignes, dernières dates, retard, alertes."""
    rows = []
    for name, source in dict(quality.get("sources", {})).items():  # type: ignore[call-overload]
        rows.append(
            {
                "source": name,
                "status": source.get("status"),
                "rows": source.get("rows"),
                "last_date": source.get("last_date"),
                "last_published": source.get("last_published"),
                "business_days_since_last": source.get("business_days_since_last"),
                "alerts": "; ".join(source.get("alerts", [])) or "none",
            }
        )
    return pd.DataFrame(rows)


def fetch_table(status: dict[str, object]) -> pd.DataFrame:
    """Résultat de chaque source au dernier téléchargement, les échecs en premier."""
    sources = status.get("sources", {})
    rows = [
        {
            "source": name,
            "ok": bool(info.get("ok")),
            "last_success_at": info.get("last_success_at"),
            "error": info.get("error") or "",
        }
        for name, info in (sources.items() if isinstance(sources, dict) else [])
        if isinstance(info, dict)
    ]
    columns = ["source", "ok", "last_success_at", "error"]
    table = pd.DataFrame(rows, columns=columns)
    return table.sort_values(["ok", "source"], kind="stable").reset_index(drop=True)


_FETCH_FAILURE = re.compile(r"Échec du téléchargement de \S+ après (\d+) essai\(s\) : (.+)")


def error_en(text: str) -> str:
    """Message d'échec de téléchargement en anglais, sans l'URL (la source est déjà nommée) ;
    les autres messages restent tels quels."""
    found = _FETCH_FAILURE.search(text)
    if not found:
        return text
    attempts, reason = found.groups()
    return f"Download failed after {attempts} attempt{'s' if attempts != '1' else ''}: {reason}"


def failed_sources(status: dict[str, object]) -> list[str]:
    """Noms lisibles des sources en échec au dernier téléchargement."""
    table = fetch_table(status)
    return [SOURCE_LABELS.get(name, name) for name in table.loc[~table["ok"], "source"]]


def backtest_r2(metrics: pd.DataFrame, period: str = "2020-2026") -> pd.DataFrame:
    """R² de la moyenne des 5 contre mean3 (avec intervalle) et contre la constante."""
    data = metrics[
        (metrics["model"] == md.ENSEMBLE)
        & (metrics["feature_set"] == "toutes")
        & (metrics["period"] == period)
    ]
    columns = ["r2_vs_mean3", "r2_ci_low", "r2_ci_high", "r2_vs_constant", "direction"]
    return data[["family", "target", *columns]]


# Test des nouvelles données (tresor.new_data) : groupe -> libellé.
NEW_DATA_GROUPS = {
    "foreign_official": "Foreign central banks' Treasuries at the Fed",
    "calendar": "Dates of Fed decisions, inflation and jobs releases",
    "foreign_rates": "German and Japanese 10-year yields",
    "all_new": "All three together",
}
HELPS, PROMISING, HURTS, NO_EFFECT = "clear gain", "promising", "hurts", "no clear effect"


def new_data_rows(
    table: pd.DataFrame, period: str = "2014-2026", target: str = "btc"
) -> pd.DataFrame:
    """Gain de R² (contre mean3) de chaque groupe sur le modèle du site, moyenne des 5, pour une
    cible. Verdict : gain net si tout l'intervalle à 90 % est au-dessus de 0 et que le gain tient
    après la correction de Holm (p < 0,05) ; prometteur si seul l'intervalle est positif ; nuit
    si tout l'intervalle est en dessous de 0 ; sinon pas d'effet net."""
    data = table[
        (table["period"] == period)
        & (table["model"] == md.ENSEMBLE)
        & (table["target"] == target)
        & (table["feature_set"] != "toutes")
    ].copy()
    data["group"] = data["feature_set"].str.removeprefix("toutes+")
    holm = data["p_holm"] if "p_holm" in data else pd.Series(np.nan, index=data.index)
    positive = data["gain_ci_low"] > 0
    data["verdict"] = np.select(
        [positive & (holm < 0.05), positive, data["gain_ci_high"] < 0],
        [HELPS, PROMISING, HURTS],
        NO_EFFECT,
    )
    order = {group: index for index, group in enumerate(NEW_DATA_GROUPS)}
    data["order"] = data["group"].map(order)
    columns = [
        "group",
        "family",
        "r2_base",
        "r2_vs_mean3",
        "gain",
        "gain_ci_low",
        "gain_ci_high",
        "weak_signals",
        "weak_right",
        "verdict",
    ]
    return data.sort_values(["order", "family"])[columns].reset_index(drop=True)


# Tri rapide puis confirmation (tresor.screen) : groupe -> libellé.
SCREEN_GROUP_LABELS = {
    "concession": "Pre-auction concession (yield vs neighbouring maturities)",
    "cross_maturity": "Recent surprises at other maturities",
    "supply": "Size vs the past year",
    "rate_range": "Yield within its 1-year range",
    "rate_vol": "Treasury volatility (VXTLT)",
    "term_premium": "ACM term premium",
    "buyer_mix": "Buyer mix at past auctions (funds, foreign)",
    "bid_dispersion": "Bid dispersion at past auctions",
    "news_uncertainty": "News: policy uncertainty and geopolitical risk",
    "news_mood": "News: tone of economic news",
}


def gain_verdict(low: float, high: float, p_holm: float) -> str:
    """Gain net si l'intervalle est positif et tient après Holm ; prometteur si seul
    l'intervalle est positif ; nuit s'il est négatif ; sinon pas d'effet net."""
    if low > 0 and pd.notna(p_holm) and p_holm < 0.05:
        return HELPS
    if low > 0:
        return PROMISING
    if high < 0:
        return HURTS
    return NO_EFFECT


def confirmed_rows(confirm: pd.DataFrame) -> pd.DataFrame:
    """Survivants du tri passés au test complet (moyenne des 5), avec leur verdict."""
    if confirm.empty:
        return confirm
    table = confirm.copy()
    table["verdict"] = [
        gain_verdict(low, high, p)
        for low, high, p in zip(
            table["gain_ci_low"], table["gain_ci_high"], table["p_holm"], strict=True
        )
    ]
    return table.sort_values("p_sign_flip").reset_index(drop=True)


# --- Tableau de bord (page d'accueil) ---------------------------------------------------------

MARKET_SERIES = {
    "yield_3m": "3-month bill",
    "yield_2y": "2-year note",
    "yield_5y": "5-year note",
    "yield_10y": "10-year note",
    "yield_30y": "30-year bond",
    "vix_close": "VIX (volatility)",
}


def market_snapshot(market: pd.DataFrame) -> pd.DataFrame:
    """Dernière valeur de chaque série du panneau « Market today » et sa variation depuis la
    valeur précédente : en points de base pour les taux, en points pour le VIX."""
    rows = []
    for series, label in MARKET_SERIES.items():
        data = market[market["series"] == series].sort_values("date")
        if data.empty:
            continue
        last = data.iloc[-1]
        previous = data["value"].iloc[-2] if len(data) > 1 else np.nan
        is_rate = series.startswith("yield_")
        change = (last["value"] - previous) * (100 if is_rate else 1)
        rows.append(
            {
                "series": series,
                "label": label,
                "value": float(last["value"]),
                "change": float(change),
                "unit": "bp" if is_rate else "pts",
                "date": last["date"],
            }
        )
    return pd.DataFrame(rows, columns=["series", "label", "value", "change", "unit", "date"])


def demand_counts(table: pd.DataFrame) -> dict[str, int]:
    """Nombre d'enchères annoncées pour chaque signal (demande plus faible, normale, plus forte)."""
    signals = table["signal"] if "signal" in table else pd.Series(dtype=str)
    return {name: int((signals == name).sum()) for name in (WEAK, NORMAL, STRONG)}


def verdict(low: float, high: float) -> str:
    """Lecture d'un intervalle à 90 % du R² contre mean3 : « better » s'il est au-dessus de 0,
    « worse » s'il est en dessous, « unclear » s'il contient 0 (ou manque)."""
    if pd.notna(low) and low > 0:
        return "better"
    if pd.notna(high) and high < 0:
        return "worse"
    return "unclear"


def scorecard(metrics: pd.DataFrame, period: str = "2020-2026") -> pd.DataFrame:
    """Grille de fiabilité : R² de la moyenne des 5 contre mean3, pour chaque famille et cible,
    avec un verdict lu dans l'intervalle à 90 % (« better » s'il est au-dessus de 0, « worse »
    s'il est en dessous, « unclear » s'il contient 0)."""
    data = backtest_r2(metrics, period).copy()
    data["verdict"] = np.where(
        data["r2_ci_low"] > 0, "better", np.where(data["r2_ci_high"] < 0, "worse", "unclear")
    )
    return data[["family", "target", "r2_vs_mean3", "r2_ci_low", "r2_ci_high", "verdict"]]


def btc_history(
    features: pd.DataFrame, buckets: list[str], start: pd.Timestamp | None = None
) -> pd.DataFrame:
    """Bid-to-cover des enchères réalisées, pour les maturités choisies, depuis `start`."""
    data = features[
        features["status"].eq("completed")
        & features["maturity_bucket"].isin(buckets)
        & features["btc"].notna()
    ]
    if start is not None:
        data = data[data["auction_date"] >= start]
    return data[["auction_date", "maturity_bucket", "btc"]].sort_values(
        ["maturity_bucket", "auction_date"], ignore_index=True
    )


def key_facts(
    metrics: pd.DataFrame, summary: pd.DataFrame, quintiles: pd.DataFrame
) -> dict[str, float]:
    """Les trois chiffres de la page d'accueil, lus dans les fichiers du backtest et de la
    stratégie (les mêmes que dans reports/chiffres_cles.md)."""
    r2 = backtest_r2(metrics).set_index(["family", "target"])["r2_vs_mean3"]
    strategy = summary[(summary["period"] == "2020-2026") & (summary["rule"] == "strategie")]
    weakest = quintiles[
        (quintiles["period"] == "2009-2026")
        & (quintiles["surprise"] == "bid_to_cover")
        & (quintiles["quintile"] == 5)
    ]
    if len(strategy) != 1 or len(weakest) != 1:
        raise ValueError("fichiers de stratégie ou de quintiles inattendus")
    return {
        "r2_coupons": float(r2.loc[("nominal_coupon", "btc")]),
        "r2_bills": float(r2.loc[("bill", "btc")]),
        "weak_move_bp": float(weakest["rate_change_mean_bp"].iloc[0]),
        "strategy_bp": float(strategy["mean_bp"].iloc[0]),
    }


# --- Base téléchargeable (page « Dataset ») ----------------------------------------------------

# Colonnes retirées des fichiers publics : leurs fournisseurs limitent la rediffusion.
RESTRICTED_COLUMNS = {
    "vix": "Cboe",
    "vix_chg_5d": "Cboe",
    "vxtlt": "Cboe",
    "vxtlt_chg_5d": "Cboe",
    "credit_spread_baa": "Moody's",
}

AUCTION_COLUMNS = {
    "cusip": "CUSIP identifier of the security",
    "auction_date": "Date of the auction",
    "announcemt_date": "Date the auction was announced",
    "issue_date": "Date the securities are issued",
    "maturity_date": "Maturity date of the security",
    "security_type": "Bill, Note or Bond",
    "security_term": 'Remaining term as published, e.g. "13-Week" or "9-Year 10-Month"',
    "original_security_term": "Term when the security was first issued",
    "reopening": "True if an existing security is sold again (reopening)",
    "family": "bill, nominal_coupon (notes and bonds), tips, frn or cmb (cash management bill)",
    "term_years": "Remaining term in years",
    "maturity_bucket": "Standard maturity used on the site, e.g. 13W or 10Y",
    "bucket_years": "That standard maturity in years",
    "series_key": "Regular series: family and standard maturity",
    "series_run": "Same series, numbered again after a long pause in auctions",
    "offering_amt": "Amount offered, in dollars",
    "auction_rate": "Auction rate in %: high yield for notes and bonds, investment rate for bills",
    "high_yield": "Highest accepted yield, in %",
    "high_discnt_rate": "Highest accepted discount rate (bills), in %",
    "high_investment_rate": "Bond-equivalent rate at the highest discount rate (bills), in %",
    "btc": "Bid-to-cover ratio: amount bid / amount accepted",
    "dealer_share": "Share of competitive bids accepted from primary dealers",
    "direct_share": "Share of competitive bids accepted from direct bidders",
    "indirect_share": "Share of competitive bids accepted from indirect bidders",
    "comp_accepted": "Competitive bids accepted, in dollars",
    "comp_tendered": "Competitive bids received, in dollars",
    "total_accepted": "All bids accepted, in dollars",
    "total_tendered": "All bids received, in dollars",
    "primary_dealer_accepted": "Accepted from primary dealers, in dollars",
    "direct_bidder_accepted": "Accepted from direct bidders, in dollars",
    "indirect_bidder_accepted": "Accepted from indirect bidders, in dollars",
    "soma_accepted": "Accepted for the Federal Reserve's own portfolio (SOMA), in dollars",
    "bid_dispersion_bp": "Highest accepted minus median rate, in basis points (bid dispersion)",
    "status": "completed, or upcoming (announced, no result yet)",
    "source": "Where the row comes from: fiscaldata, treasurydirect or treasurydirect_upcoming",
}

MODEL_ID_COLUMNS = {
    "cusip": "CUSIP identifier of the security",
    "auction_date": "Date of the auction",
    "family": "bill or nominal_coupon (notes and bonds)",
    "maturity_bucket": "Standard maturity, e.g. 13W or 10Y",
    "series_run": "Regular series of the auction",
    "status": "completed, or upcoming (announced, no result yet)",
    "reopening": "True if an existing security is sold again",
    "offering_amt": "Amount offered, in dollars",
    "offering_estimated": "True if the amount is not announced yet (previous amount used)",
    "btc": "Target: bid-to-cover ratio",
    "dealer_share": "Target: primary dealer share",
    "indirect_share": "Target: indirect bidder share",
    "tail_bp": "Target: auction rate minus the market rate of the day before, in bp",
}

FORECAST_COLUMNS = {
    "cusip": "CUSIP identifier of the security",
    "auction_date": "Date of the auction",
    "target": "Measure forecast: btc, dealer_share, indirect_share or tail_bp",
    "model": "Model: moyenne_5 is the 5-model average used on the site",
    "family": "bill or nominal_coupon (notes and bonds)",
    "maturity_bucket": "Standard maturity, e.g. 13W or 10Y",
    "predicted_at": "When the forecast was made (UTC); frozen on auction day",
    "pred": "Forecast",
    "bench_mean3": "Average of the last 3 auctions of the same maturity, the benchmark",
    "offering_amt": "Amount offered, in dollars",
    "offering_estimated": "True if the amount was not announced yet (previous amount used)",
    "actual": "Published result, once known",
    "status": "en_attente (waiting), realisee (result in) or sans_resultat (no result)",
    "error": "actual − pred",
    "bench_error": "actual − bench_mean3",
}


def public_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Table telle qu'elle est publiée : sans les colonnes à diffusion restreinte."""
    return frame.drop(columns=[c for c in RESTRICTED_COLUMNS if c in frame.columns])


def column_guide(frame: pd.DataFrame, meanings: dict[str, str]) -> pd.DataFrame:
    """Une ligne par colonne publiée : nom et sens (les variables du modèle ont leur libellé)."""
    rows = []
    for column in public_table(frame).columns:
        meaning = meanings.get(column)
        if meaning is None:
            label = feature_label(column)
            if column in ft.TESTED_COLUMNS:  # testées, hors du modèle du site
                meaning = f"Candidate predictor (tested, not in the site's model): {label}"
            elif label != column:
                meaning = f"Predictor: {label}, known before the auction"
            else:
                meaning = "–"
        rows.append({"column": column, "meaning": meaning})
    return pd.DataFrame(rows, columns=["column", "meaning"])


# --- Jeu « Beat the model » -----------------------------------------------------------------
# Un « plus haut ou plus bas » : le visiteur voit une vraie enchère passée (notes et bonds) avec
# l'essentiel de ce qui était connu la veille, et dit si la demande (bid-to-cover) finira au-dessus
# ou en dessous de son niveau habituel (moyenne des 3 dernières enchères). La réponse s'affiche
# tout de suite, avec ce qu'avait dit le modèle à l'époque (backtest : appris seulement sur les
# trimestres précédents). Le résultat n'est jamais montré avant la réponse.

GAME_ROUNDS = 10
UP, DOWN = "up", "down"
GAME_CLUES = (
    "btc_lag1",
    "offering_amt",
    "offering_estimated",
    "offering_change",
    "is_reopening",
    "vix",
    "rate_chg_since_announce",
)


def game_pool(backtest: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    """Enchères jouables : notes et bonds du backtest (moyenne des 5, bid-to-cover), avec les
    indices connus la veille. Sont écartées les enchères sans niveau habituel et celles dont le
    résultat, arrondi comme affiché, égale ce niveau (ni plus haut ni plus bas)."""
    data = backtest[
        (backtest["model"] == md.ENSEMBLE)
        & (backtest["target"] == "btc")
        & (backtest["feature_set"] == "toutes")
        & (backtest["family"] == "nominal_coupon")
    ].dropna(subset=["actual", "prediction", "mean3"])
    data = data[
        (data["actual"].round(2) != data["mean3"].round(2)) & (data["prediction"] != data["mean3"])
    ]
    clues = features[["cusip", "auction_date", *GAME_CLUES]]
    pool = data.merge(clues, on=["cusip", "auction_date"], how="inner")
    keep = ["cusip", "auction_date", "family", "maturity_bucket", "actual", "prediction", "mean3"]
    return pool[keep + list(GAME_CLUES)].sort_values(["auction_date", "cusip"], ignore_index=True)


def game_draw(pool: pd.DataFrame, seed: int, rounds: int = GAME_ROUNDS) -> pd.DataFrame:
    """Les enchères d'une partie, tirées au hasard sans remise (même graine, même partie)."""
    rng = np.random.default_rng(seed)
    picked = rng.choice(len(pool), size=min(rounds, len(pool)), replace=False)
    return pool.iloc[picked].reset_index(drop=True)


def game_round(choice: str, row: pd.Series) -> dict[str, object]:
    """Une manche : le choix du joueur (UP ou DOWN), le vrai sens par rapport au niveau
    habituel, le sens annoncé par le modèle, et qui avait raison."""
    truth = UP if row["actual"] > row["mean3"] else DOWN
    model = UP if row["prediction"] > row["mean3"] else DOWN
    return {"choice": choice, "truth": truth, "model": model,
            "you_right": choice == truth, "model_right": model == truth}  # fmt: skip


def game_summary(results: list[dict[str, object]]) -> dict[str, object]:
    """Bilan d'une partie : bonnes réponses du joueur et du modèle, et un verdict."""
    you = sum(bool(r["you_right"]) for r in results)
    model = sum(bool(r["model_right"]) for r in results)
    if not results:
        verdict = "No auction played yet."
    elif you > model:
        verdict = "You beat the model. Treasury desks are hiring."
    elif you < model:
        verdict = "The model wins this one. Demand is harder to call than it looks."
    else:
        verdict = "A draw: you read the auctions as well as the model."
    return {"played": len(results), "you": you, "model": model, "verdict": verdict}


def game_history(auctions: pd.DataFrame, row: pd.Series, count: int = 8) -> pd.DataFrame:
    """Les `count` derniers bid-to-cover de la même maturité avant l'enchère jouée (connus la
    veille), du plus ancien au plus récent."""
    past = auctions[
        (auctions["family"] == row["family"])
        & (auctions["maturity_bucket"] == row["maturity_bucket"])
        & (auctions["auction_date"] < row["auction_date"])
    ].dropna(subset=["btc"])
    past = past.sort_values("auction_date", kind="stable").tail(count)
    return past[["auction_date", "btc"]].reset_index(drop=True)


# --- Fourchettes de prévision (module intervals) ------------------------------------------------


def live_ranges(tracking: pd.DataFrame, backtest: pd.DataFrame) -> pd.DataFrame:
    """Enchères réalisées du suivi en direct (moyenne des 5, bid-to-cover), avec la fourchette
    qu'elles avaient : erreurs du backtest connues avant chaque enchère."""
    done = live_results(tracking, "btc").rename(columns={"pred": "prediction"})
    if done.empty:
        return done.assign(low=[], high=[], inside=[])
    past = iv.errors(backtest)
    parts = [
        iv.attach(part, iv.half_widths(past, pd.Timestamp(day)), "prediction")
        for day, part in done.groupby("auction_date")
    ]
    ranges = pd.concat(parts, ignore_index=True).dropna(subset=["low", "high"])
    inside = (ranges["actual"] >= ranges["low"]) & (ranges["actual"] <= ranges["high"])
    return ranges.assign(inside=inside)


def range_text(low: float, high: float) -> str:
    """« 2.33–2.57 », ou « – » sans fourchette."""
    if pd.isna(low) or pd.isna(high):
        return "–"
    return f"{en(low, 2)}–{en(high, 2)}"


# --- « 7 chances sur 10 », bilan du direct par famille ---------------------------------------


def chance_words(below: float) -> tuple[int, str]:
    """Côté le plus probable, en dixièmes : (7, « 7 in 10 chance of below-usual demand »)."""
    tenths = round(max(below, 1 - below) * 10)
    if tenths == 5:
        return 5, "A coin toss: above or below usual"
    side = "below" if below > 0.5 else "above"
    return tenths, f"{tenths} in 10 chance of {side}-usual demand"


def add_chances(
    upcoming: pd.DataFrame, backtest: pd.DataFrame, today: pd.Timestamp
) -> pd.DataFrame:
    """Ajoute `chance_below` : probabilité que la demande tombe sous son niveau habituel."""
    if upcoming.empty:
        return upcoming
    past = iv.errors(backtest)
    return upcoming.assign(
        chance_below=iv.chance_below(upcoming, past, today, "pred_btc", "bench_mean3_btc")
    )


def live_record(live: pd.DataFrame) -> pd.DataFrame:
    """Direct, bid-to-cover, par famille : prévision plus proche, niveau habituel plus proche,
    égalités (erreurs comparées à 2 décimales, comme affichées) et gain sur les erreurs."""
    rows = []
    for family in FAMILY_LABELS:
        part = live[live["family"] == family]
        if part.empty:
            continue
        verdicts = [
            closer(e, b, 2) for e, b in zip(part["error"], part["bench_error"], strict=True)
        ]
        reference = float((part["bench_error"] ** 2).sum())
        rows.append(
            {
                "family": family,
                "auctions": len(part),
                "wins": verdicts.count(FORECAST),
                "losses": verdicts.count(LAST3),
                "ties": verdicts.count(TIE),
                "gain": 1 - float((part["error"] ** 2).sum()) / reference if reference else np.nan,
            }
        )
    return pd.DataFrame(rows, columns=["family", "auctions", "wins", "losses", "ties", "gain"])


DRIVER_LABELS = {
    "past_results": "Recent results",
    "size_calendar": "Size and date",
    "markets": "Markets",
}


def calibration(chances: pd.DataFrame, minimum: int = 10) -> pd.DataFrame:
    """Chance annoncée et fréquence observée, par famille et tranche de 10 points."""
    grouped = chances.assign(slot=(chances["chance"] * 10).astype(int).clip(0, 9)).groupby(
        ["family", "slot"]
    )
    table = grouped.agg(
        said=("chance", "mean"), happened=("below", "mean"), auctions=("below", "size")
    ).reset_index()
    return table[table["auctions"] >= minimum].reset_index(drop=True)
