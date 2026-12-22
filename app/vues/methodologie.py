"""Page « Methodology » : question, sources, variables, validation, résultats et limites.

Les chiffres cités sont lus dans les fichiers du backtest et de la stratégie.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor import intervals as iv
from tresor import journal_theme, story
from tresor import models as md
from tresor.formats import en

r2 = ad.backtest_r2(ui.csv("backtest_metrics.csv")).set_index(["family", "target"])
summary = ui.csv("strategy_summary.csv").set_index(["period", "rule"])
coupons = en(r2.loc[("nominal_coupon", "btc"), "r2_vs_mean3"] * 100, 1, sign=True)
loss_all = en(-summary.loc[("2014-2026", "strategie"), "mean_bp"], 1)
loss_recent = en(-summary.loc[("2020-2026", "strategie"), "mean_bp"], 1)

ui.page_header("How it works", "One real auction, from the announcement to the result.")

# --- L'histoire d'une vraie enchère, en cinq scènes --------------------------------------------
tracking = ui.parquet("live_tracking.parquet")
lot_rows = story.pick(tracking)
if not lot_rows.empty:
    site = lot_rows.loc[[md.ENSEMBLE]].reset_index()
    day = pd.Timestamp(site["auction_date"].iloc[0])
    past = iv.errors(ui.parquet("backtest_predictions.parquet"))
    ranged = iv.attach(site, iv.half_widths(past, day), "pred").iloc[0]
    chance = iv.chance_below(site, past, day, "pred", "bench_mean3").iloc[0]
    history = ad.btc_history(
        ui.parquet("features.parquet", folder="clean"), [ranged["maturity_bucket"]]
    )
    last3 = history[history["auction_date"] < day]["btc"].tail(3)
    if pd.notna(ranged["low"]) and len(last3) == 3:
        lot = story.Lot(
            title=ad.auction_title(ranged["maturity_bucket"], ranged["family"], False),
            day=ui.date_en(day, year=False),
            size=ad.amount(ranged["offering_amt"]),
            last3=list(last3),
            usual=ranged["bench_mean3"],
            votes={ad.MODEL_LABELS[name]: lot_rows.loc[name, "pred"] for name in md.MODEL_NAMES},
            forecast=ranged["pred"],
            low=ranged["low"],
            high=ranged["high"],
            chance_text=f"{ui.chance_sentence(chance)}." if pd.notna(chance) else "",
            actual=ranged["actual"],
        )
        drawing = story.scenes(lot)
        if ui.site_mode() == ui.FINANCE:
            drawing = journal_theme.colours(drawing)
        st.markdown(drawing, unsafe_allow_html=True)


def section(items: list[str]) -> str:
    """Une liste à puces, dans un volet que l'on ouvre."""
    bullets = "".join(f"<li>{item}</li>" for item in items)
    return f'<div class="tr-body"><ul>{bullets}</ul></div>'


# --- Le détail, à la demande ---------------------------------------------------------------------
SECTIONS = {
    "The data": [
        "<b>In the model</b>: auction results, yields, debt and cash (US Treasury), the VIX (Cboe),"
        " the dollar, Fed balance sheet, credit spreads and inflation expectations (FRED), dealer"
        " positions (New York Fed), futures positions (CFTC).",
        "<b>Tested, not kept</b>: foreign yields (Bundesbank, Japan's Ministry of Finance),"
        " foreign central banks' holdings, the calendar of announcements, VXTLT, the ACM term"
        " premium, the buyer mix, and news indices (Baker, Bloom & Davis; San Francisco Fed;"
        " Caldara & Iacoviello).",
        "<b>No peeking</b>: every value carries the date it became public; anything published on"
        " auction day or later is rejected.",
    ],
    "The tests": [
        "Every quarter since 2014, the models learn from all past auctions, then are judged on the"
        " next quarter.",
        "The forecast is the average of 5 models, a choice made on principle, not on results.",
        "<b>Likely range</b>: the error stayed under it 80% of the time over the last 3 years, for"
        " that maturity (split conformal prediction). The <b>chances</b> use the errors of all"
        " bills, or of all notes and bonds.",
    ],
    "The results": [
        f"<b>Bid-to-cover, notes and bonds</b>: {coupons}% R² against the last-3 average over"
        " 2020-2026; not proven against a harder rule (weighted average).",
        "<b>Dealer share, notes and bonds</b>: the models did worse than the last-3 average, so"
        " the forecast is now pulled toward it.",
        "<b>Tail</b>: mostly the market move of the day.",
        f"<b>Trading on it</b> loses {loss_all} bp per trade after costs ({loss_recent} bp since"
        " 2020).",
    ],
    "The limits": [
        "Auctions are announced only a few days ahead, sometimes without their size (then"
        " estimated).",
        "The tail is measured against the previous close, not the 1 pm when-issued yield, which"
        " is paid data. It can differ from the tail quoted in the press, even in sign.",
        "The 2015, 2021 and 2023 debt-ceiling episodes inflate part of the results for bills.",
    ],
    "Glossary": [
        "<b>Bid-to-cover</b>: bids per dollar sold. Low = weak demand.",
        "<b>Usual level</b>: average of the last 3 auctions of the same maturity.",
        "<b>Bills</b>: 4 to 52 weeks. <b>Notes and bonds</b>: 2 to 30 years.",
        "<b>Dealer share</b>: bought by the primary dealers, banks required to bid."
        " <b>Indirect share</b>: foreign central banks, funds.",
        "<b>Tail</b>: auction yield minus the previous close. <b>bp</b>: 0.01 percentage point.",
        "<b>R²</b>: share of the simple rule's squared errors that the forecast avoids.",
        "<b>SHAP</b>: how much each variable weighs in a forecast.",
    ],
}
st.subheader("More detail")
for title, items in SECTIONS.items():
    with st.expander(title):
        st.markdown(section(items), unsafe_allow_html=True)


def points(value: float) -> str:
    """Gain de R² en points de pourcentage, signé, à deux décimales : « +0.60 pt » (avec une
    seule, −0,02 s'afficherait « +0.0 » et ferait croire à un intervalle positif)."""
    if value < 0 and round(value * 100, 2) == 0:  # −0,00002 : le signe reste visible
        return "−0.00 pt"
    return en(value * 100, 2, sign=True, suffix=" pt")


def gain_cell(row: pd.Series) -> tuple[str, str]:
    """« +0.60 pt [−0.02 pt; +1.30 pt] · no clear effect », coloré selon le verdict."""
    css = {ad.HELPS: "tr-up", ad.PROMISING: "tr-up", ad.HURTS: "tr-down", ad.NO_EFFECT: ""}
    text = (
        f"{points(row['gain'])} [{points(row['gain_ci_low'])};"
        f" {points(row['gain_ci_high'])}] · {row['verdict']}"
    )
    return text, css[row["verdict"]]


def new_data_lines(rows: pd.DataFrame, prefix: str = "") -> list[list[str | tuple[str, str]]]:
    """Une ligne par groupe de données : notes et bonds, puis bills."""
    lines = []
    for group, part in rows.groupby("group", sort=False):
        cells: list[str | tuple[str, str]] = [prefix + ad.NEW_DATA_GROUPS.get(group, group)]
        for family in ("nominal_coupon", "bill"):
            row = part[part["family"] == family]
            cells.append("–" if row.empty else gain_cell(row.iloc[0]))
        lines.append(cells)
    return lines


def new_data_panel() -> str | None:
    """Les nouvelles données testées en novembre 2026, avec et sans, sur le modèle du site."""
    if not (ui.OUTPUT_DIR / "new_data_test.csv").exists():
        return None
    table = ui.csv("new_data_test.csv")
    headers = ["Data added", "Notes and bonds", "Bills"]
    body = ui.table(headers, new_data_lines(ad.new_data_rows(table)), wrap={0, 1, 2})
    others = [target for target in ad.TARGET_LABELS if target != "btc"]
    lines = []
    for target in others:
        rows = ad.new_data_rows(table, target=target)
        if not rows.empty:
            lines += new_data_lines(rows, prefix=f"{ad.TARGET_LABELS[target].capitalize()}: ")
    if lines:
        body += (
            '<div class="tr-panel-head" style="margin-top:14px">Other measures</div>'
            + ui.table(headers, lines, wrap={0, 1, 2})
        )
    note = (
        "Change in R² against the last-3 average when the data is added to the site's model:"
        " 5-model average, same walk-forward 2014-2026, 90% interval; bid-to-cover first, then"
        " the other measures. <b>Promising</b>: the whole interval is above zero, but with 32"
        " comparisons such a result can come from chance (it does not survive a Holm"
        " correction). A group joins the site's model only with a <b>clear gain</b>, which"
        " survives it. None does so far: German and Japanese yields are the closest, for the"
        " bid-to-cover of notes and bonds (positive in 10 of 13 years)."
    )
    return ui.panel("New data tested (November 2026)", body, note)


def screened_panel(
    names: tuple[str, str] = ("feature_screen.csv", "feature_confirm.csv"),
    title: str = "Other ideas screened (December 2026)",
    counted: int | None = None,
) -> str | None:
    """Idées triées vite, puis confirmation des survivantes. `counted` : nombre de comparaisons
    de la correction de Holm, s'il dépasse celles de ce tri (idées déjà regardées avant)."""
    if not all((ui.OUTPUT_DIR / name).exists() for name in names):
        return None
    screened = ui.csv(names[0])
    tested = screened[screened["group"] != "placebo"]
    try:
        confirm = ad.confirmed_rows(ui.csv(names[1]))
    except pd.errors.EmptyDataError:
        confirm = pd.DataFrame()
    if not confirm.empty and "screened_comparisons" in confirm:
        counted = int(confirm["screened_comparisons"].max())
    css = {ad.HELPS: "tr-up", ad.PROMISING: "tr-up", ad.HURTS: "tr-down", ad.NO_EFFECT: ""}
    lines = []
    for row in confirm.itertuples():
        text = (
            f"{points(row.gain)} [{points(row.gain_ci_low)}; {points(row.gain_ci_high)}]"
            f" · {row.verdict}"
        )
        lines.append(
            [
                escape(ad.SCREEN_GROUP_LABELS.get(row.group, row.group)),
                escape(f"{ad.FAMILY_LABELS[row.family]} · {ad.TARGET_LABELS[row.target]}"),
                f"{row.years_positive} of {row.years}",
                (text, css[row.verdict]),
            ]
        )
    body = (
        ui.table(
            ["Idea", "Auctions · measure", "Years with a gain", "Gain, all 5 models"],
            lines,
            right={2},
            wrap={0, 1, 3},
        )  # fmt: skip
        if lines
        else '<div class="tr-body"><p>No idea passed the quick screen.</p></div>'
    )
    note = (
        f"{len(tested)} combinations screened with the 3 linear models (ideas × securities ×"
        f" measures); {int(tested['survives'].sum())} beat a placebo of pure noise and passed"
        " to the full 5-model test shown here (2014-2026, 90% interval). The Holm correction"
        f" counts all {counted or len(tested)} combinations screened up to then."
    )
    return ui.panel(title, body, note)


def light_model_panel() -> str | None:
    """Le modèle du site sans les 7 variables FRED et Cboe : la prévision tient-elle ?"""
    name = "experiments/sans_fred_cboe.csv"
    if not (ui.OUTPUT_DIR / name).exists():
        return None
    table = ui.csv(name)
    table = table[table["period"] == "2014-2026"]
    lines = []
    for target in ad.TARGET_LABELS:
        for family in ("nominal_coupon", "bill"):
            row = table[(table["target"] == target) & (table["family"] == family)]
            if row.empty:
                continue
            row = row.iloc[0]
            lines.append(
                [
                    escape(f"{ad.FAMILY_LABELS[family]} · {ad.TARGET_LABELS[target]}"),
                    en(row["r2_with"] * 100, 1, suffix="%"),
                    en(row["r2_without"] * 100, 1, suffix="%"),
                    f"{points(row['gap'])} [{points(row['gap_ci_low'])};"
                    f" {points(row['gap_ci_high'])}]",
                ]
            )
    body = ui.table(
        ["Auctions · measure", "With", "Without", "Change"], lines, right={1, 2}, wrap={0, 3}
    )
    note = (
        "The site's model run again without its 7 FRED and Cboe inputs (dollar, credit"
        " spread, inflation expectations, reverse repo, Fed balance sheet, VIX): R² against the"
        " last-3 average, 5-model average, walk-forward 2014-2026, 90% interval. The rule, set"
        " before the run: no loss beyond 2 points at the bottom of the interval for the"
        " bid-to-cover. It holds: the forecast does not depend on these inputs."
    )
    return ui.panel("Without FRED and Cboe data (December 2026)", body, note)


# --- Recherche : les données testées et écartées, repliées pour ne pas noyer l'essentiel -------
with st.expander("Research notes"):
    ui.small(
        "Ideas tested on the same auctions. One joins the model only if its gain survives a"
        " correction for the number of ideas tried. None has so far."
    )
    panels = (
        new_data_panel(),
        screened_panel(),
        screened_panel(
            ("experiments/new_sources_screen.csv", "experiments/new_sources_confirm.csv"),
            "Three more free sources (December 2026)",
        ),
        light_model_panel(),
    )
    for panel in panels:
        if panel is not None:
            st.markdown(panel, unsafe_allow_html=True)

ui.next_step(
    "vues/donnees.py",
    "Data",
    "Download everything.",
)
