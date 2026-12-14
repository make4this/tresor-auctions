"""Page « Methodology » : question, sources, variables, validation, résultats et limites.

Les chiffres cités sont lus dans les fichiers du backtest et de la stratégie.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor.formats import en

r2 = ad.backtest_r2(ui.csv("backtest_metrics.csv")).set_index(["family", "target"])
summary = ui.csv("strategy_summary.csv").set_index(["period", "rule"])
coupons = en(r2.loc[("nominal_coupon", "btc"), "r2_vs_mean3"] * 100, 1, sign=True)
loss_all = en(-summary.loc[("2014-2026", "strategie"), "mean_bp"], 1)
loss_recent = en(-summary.loc[("2020-2026", "strategie"), "mean_bp"], 1)

ui.page_header(
    "How it works",
    "Five steps, every weekday evening. The details, the limits and a glossary follow.",
)
STEPS = [
    ("Collect", "Free public data: auction results, yields, Fed and Treasury figures, market"
                " positioning, news (20 tables)."),
    ("Keep only the past", "Each number carries the date it became public; a forecast only uses"
                           " what was public the evening before the auction."),
    ("Learn", "Five models (Ridge, Lasso, ElasticNet, Random Forest, LightGBM) learn from every"
              " past auction since 2009; their average is the forecast."),
    ("Compare", "The forecast bid-to-cover is compared with the usual level: the average of the"
                " last 3 auctions of the same maturity."),
    ("Flag", f"{ad.WEAK.capitalize()} if the forecast is at least 0.08 below usual,"
             f" {ad.STRONG} if 0.08 above, otherwise {ad.NORMAL}."),
]  # fmt: skip
st.markdown(
    '<div class="tr-steps">'
    + "".join(
        f'<div class="tr-step"><div class="tr-step-n">{i:02d}</div><div class="tr-step-title">'
        f'{escape(title)}</div><div class="tr-step-text">{escape(text)}</div></div>'
        for i, (title, text) in enumerate(STEPS, start=1)
    )
    + "</div>",
    unsafe_allow_html=True,
)


def section(title: str, items: list[str], intro: str = "") -> str:
    """Un panneau de texte : phrase d'introduction facultative et liste à puces."""
    lead = f"<p>{intro}</p>" if intro else ""
    bullets = "".join(f"<li>{item}</li>" for item in items)
    return ui.panel(title, f'<div class="tr-body">{lead}<ul>{bullets}</ul></div>')


SECTIONS = [
    section(
        "The question",
        [
            "the <b>bid-to-cover ratio</b> (amount bid / amount sold);",
            "the <b>dealer share</b>: what the primary dealers, banks required to bid, end up"
            " buying;",
            "the <b>indirect share</b>: bidders such as foreign central banks and funds;",
            "the <b>tail</b>: the auction yield minus the market yield of the day before.",
        ],
        "Before each US Treasury auction, how strong will demand be? Four measures are"
        " forecast, separately for notes and bonds (2 to 30 years) and bills (4 to 52 weeks):",
    ),
    section(
        "The data, all public and free",
        [
            "<b>US Treasury</b>: auction results since 2000 (Fiscal Data, TreasuryDirect), the"
            " auction calendar, the yield curve, bill rates, public debt and the Treasury's cash"
            " balance;",
            "<b>Cboe</b>: the VIX volatility index;",
            "<b>FRED</b> (St. Louis Fed): dollar index, Fed balance sheet, reverse repo, Baa"
            " credit spread, inflation expectations;",
            "<b>New York Fed</b>: primary dealer positions; <b>CFTC</b>: positioning in Treasury"
            " futures;",
            "<b>Collected and tested, not in the model</b>: foreign central banks' Treasuries"
            " held at the Fed and the dates of inflation and jobs releases (FRED), the dates of"
            " Fed decisions (federalreserve.gov), German (Bundesbank) and Japanese (Ministry of"
            " Finance) 10-year yields, Treasury volatility (Cboe VXTLT), the ACM term premium"
            " (New York Fed), the buyer mix at past auctions (Treasury) and three news indices"
            " built from newspaper articles: economic policy uncertainty (Baker, Bloom & Davis),"
            " the tone of economic news (San Francisco Fed) and geopolitical risk (Caldara &"
            " Iacoviello). See the research notes at the bottom.",
        ],
    ),
    section(
        "Only what was known before the auction",
        [
            "Every value carries the date it became <b>public</b>, not the date it refers to.",
            "For an auction on day <i>t</i>, a variable only uses values published <b>strictly"
            " before</b> <i>t</i>; a blocking check rejects anything else.",
            "Where the archive of first releases exists (FRED's ALFRED), the real first-release"
            " date is used.",
        ],
    ),
    section(
        "How the models are tested",
        [
            "<b>Walk-forward</b>: every quarter since 2014, models are trained on all past"
            " auctions (since 2009) and tested on the next quarter.",
            "<b>Benchmark</b>: the average of the last 3 auctions of the same maturity.",
            "<b>Reference forecast</b>: the average of 5 models (Ridge, Lasso, ElasticNet,"
            " Random Forest, LightGBM), chosen on principle rather than on results.",
            "<b>Pick and judge separately</b>: the best single model is picked on 2014-2019 and"
            " judged on 2020-2026, with confidence intervals.",
            "<b>Likely range</b> (split conformal prediction): forecast ± the error the model"
            " stayed under 80% of the time over the previous 3 years, per maturity; checked"
            " quarter by quarter on errors known at the time.",
        ],
    ),
    section(
        "Results",
        [
            "The <b>bid-to-cover of notes and bonds</b> is the most reliable result:"
            f" {coupons}% R² against the last-3 average over 2020-2026.",
            "The <b>extra sources</b> (dealers, CFTC, liquidity) improve no measure, and"
            " slightly hurt some.",
            "The <b>dealer share</b> of notes and bonds is poorly forecast since 2020; the"
            " <b>tail</b> mostly reflects the market move of the day.",
            f"A <b>trading strategy</b> based on the signal loses {loss_all} bp per trade after"
            f" costs over 2014-2026 ({loss_recent} bp over 2020-2026) and does not beat always"
            " being short.",
        ],
    ),
    section(
        "Limits",
        [
            "The Treasury announces auctions only a few days ahead, sometimes before their size"
            " (the size is then estimated).",
            "The tail is approximated with the previous close: the true benchmark, the 1 pm"
            " when-issued yield, is paid data.",
            "The 2015, 2021 and 2023 debt-ceiling episodes inflate part of the results for bills.",
            "The 0.5 bp cost per trade is an assumption.",
        ],
    ),
]

for start in range(0, len(SECTIONS), 2):
    left, right = st.columns(2, gap="medium")
    left.markdown(SECTIONS[start], unsafe_allow_html=True)
    if start + 1 < len(SECTIONS):
        right.markdown(SECTIONS[start + 1], unsafe_allow_html=True)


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
    body = ui.table(headers, new_data_lines(ad.new_data_rows(table)), wrap={0})
    others = [target for target in ad.TARGET_LABELS if target != "btc"]
    lines = []
    for target in others:
        rows = ad.new_data_rows(table, target=target)
        if not rows.empty:
            lines += new_data_lines(rows, prefix=f"{ad.TARGET_LABELS[target].capitalize()}: ")
    if lines:
        body += (
            '<div class="tr-panel-head" style="margin-top:14px">Other measures</div>'
            + ui.table(headers, lines, wrap={0})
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


def screened_panel() -> str | None:
    """Autres idées (décembre 2026) : tri rapide, puis confirmation des survivantes."""
    names = ("feature_screen.csv", "feature_confirm.csv")
    if not all((ui.OUTPUT_DIR / name).exists() for name in names):
        return None
    screened = ui.csv("feature_screen.csv")
    tested = screened[screened["group"] != "placebo"]
    try:
        confirm = ad.confirmed_rows(ui.csv("feature_confirm.csv"))
    except pd.errors.EmptyDataError:
        confirm = pd.DataFrame()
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
            wrap={0, 1},
        )  # fmt: skip
        if lines
        else '<div class="tr-body"><p>No idea passed the quick screen.</p></div>'
    )
    note = (
        f"{len(tested)} combinations screened with the 3 linear models (ideas × securities ×"
        f" measures); {int(tested['survives'].sum())} beat a placebo of pure noise and passed"
        " to the full 5-model test shown here (2014-2026, 90% interval). The Holm correction"
        f" counts all {len(tested)} screened combinations."
    )
    return ui.panel("Other ideas screened (December 2026)", body, note)


st.markdown(
    section(
        "Glossary",
        [
            "<b>Bid-to-cover</b>: amount bid ÷ amount sold; 2.5 means investors asked for 2.5"
            " times what was sold. Low = weak demand.",
            "<b>Usual level</b>: the average bid-to-cover of the last 3 auctions of the same"
            " maturity, the simple rule the forecast must beat.",
            "<b>Bills / notes and bonds</b>: Treasury debt of 4 to 52 weeks / of 2 to 30 years.",
            "<b>Dealer share</b>: what the primary dealers, banks required to bid, end up buying;"
            " <b>indirect share</b>: bidders such as foreign central banks and funds.",
            "<b>Tail</b>: the auction yield minus the market yield of the day before.",
            "<b>bp</b>: basis point, 0.01 percentage point of yield.",
            "<b>R² against the last-3 average</b>: 1 − (model squared error / squared error of"
            " the last-3 average); above 0, the model does better.",
            "<b>Duration</b>: sensitivity of a bond to yields; <i>short duration</i> gains when"
            " yields rise.",
            "<b>Permutation / SHAP</b>: what a variable adds out of sample / how much it weighs"
            " in the model.",
        ],
    ),
    unsafe_allow_html=True,
)

# --- Recherche : les données testées et écartées, repliées pour ne pas noyer l'essentiel -------
with st.expander("Research notes: new data tested, none added so far"):
    ui.small(
        "Each idea is added to the site's model and tested on the same auctions; it joins only"
        " if the gain holds after correcting for the number of ideas tried."
    )
    for panel in (new_data_panel(), screened_panel()):
        if panel is not None:
            st.markdown(panel, unsafe_allow_html=True)

ui.next_step(
    "vues/donnees.py",
    "Data",
    "Download the database, and check that every source is up to date.",
)
