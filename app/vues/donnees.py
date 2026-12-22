"""Page « Data » : l'état des sources en un coup d'œil, la base du site téléchargeable en CSV
avec le sens de chaque colonne, les taux du jour et, à la demande, le rapport de qualité."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor.formats import en

ui.page_header(
    "Data",
    "Free CSV downloads, rebuilt every weekday evening.",
)

# --- Les sources sont-elles à jour ? Une ligne par source, en couleur -------------------------
quality_report = ui.json_file("data_quality.json")
quality = ad.quality_table(quality_report)
colours = ui.status_colours()
words = {"vert": "up to date", "orange": "to check", "rouge": "problem"}
# Fiscal Data en retard mais TreasuryDirect couvre la période : rien ne manque, on le dit.
covered = any(
    w.startswith("fiscaldata_auctions") and "TreasuryDirect couvre sans trou" in w
    for w in quality_report.get("warnings", [])
)
source_rows = [
    [
        f'<span class="tr-dot" style="background:{colours.get(item.status, ui.MUTED)}"></span>'
        f"{escape(ad.SOURCE_LABELS.get(item.source, item.source))}",
        escape(
            "behind, covered"
            if covered and item.source == "fiscaldata_auctions"
            else words.get(item.status, item.status)
        ),
        escape(ui.day_en(item.last_date, year=False)),
    ]
    for item in quality.itertuples()
]
status_line = {
    "vert": "Every source is up to date.",
    "orange": "Everything works; one point is worth checking (see the full report below).",
    "rouge": "A problem needs fixing: the forecasts use each source's latest saved data.",
}.get(str(quality_report.get("status", "")), "")
if covered and quality_report.get("status") == "orange":
    status_line = (
        "Fiscal Data has stopped publishing results for now; TreasuryDirect covers the same"
        " auctions, so nothing is missing."
    )
st.markdown(
    ui.panel(
        "Are the sources up to date?",
        ui.table(["Source", "Status", "Latest data"], source_rows, right={2}, wrap={0}),
        escape(status_line),
    ),
    unsafe_allow_html=True,
)

DATASETS = [
    (
        "auctions",
        "Treasury auctions since 2000",
        "auctions.parquet",
        "clean",
        "treasury_auctions.csv",
        ad.AUCTION_COLUMNS,
        "Every bill, note, bond, TIPS, FRN and cash management bill auction since 2000, cleaned:"
        " auctions found in both Fiscal Data and TreasuryDirect are merged, and the announced"
        " auctions are included.",
    ),
    (
        "model",
        "Model dataset (point-in-time)",
        "features.parquet",
        "clean",
        "model_dataset_point_in_time.csv",
        ad.MODEL_ID_COLUMNS,
        "One row per bill, note and bond auction since 2000: the predictors used by the models,"
        " the candidate predictors tested since November 2026 (not used by the site's model), each"
        " built only from values published strictly before the auction day, and the 4 measures"
        " to forecast. The models learn from 2009 on; earlier rows feed the last-auction"
        " averages.",
    ),
    (
        "forecasts",
        "Forecast log",
        "live_tracking.parquet",
        "output",
        "forecast_log.csv",
        ad.FORECAST_COLUMNS,
        "Every live forecast, frozen on auction day and never changed afterwards, with the"
        " published result once it is known.",
    ),
]

for key, title, name, folder, filename, meanings, text in DATASETS:
    frame = ui.parquet(name, folder=folder)
    public = ad.public_table(frame)
    dates = pd.to_datetime(frame["auction_date"])
    first, last = (f"{dates.min():%Y}", f"{dates.max():%Y}") if not frame.empty else ("–", "–")
    period = first if first == last else f"{first}–{last}"
    data = ui.public_csv(name, folder=folder)
    with ui.box(f"dataset_{key}", title):
        st.markdown(
            f'<div class="tr-small" style="margin-bottom:0.4rem">{escape(text)}</div>'
            + ui.stats(
                [
                    (en(len(public), 0), "rows"),
                    (en(public.shape[1], 0), "columns"),
                    (period, "auction dates"),
                    (en(len(data) / 1e6, 1, suffix=" MB"), "CSV size"),
                ]
            ),
            unsafe_allow_html=True,
        )
        st.download_button(
            f"Download {filename}",
            data=data,
            file_name=filename,
            mime="text/csv",
            icon=":material/download:",
            key=f"download_{key}",
        )
        with st.expander("What each column means"):
            guide = ad.column_guide(frame, meanings)
            st.markdown(
                ui.table(
                    ["Column", "Meaning"],
                    [
                        [f"<code>{escape(c)}</code>", escape(m)]
                        for c, m in guide.itertuples(index=False)
                    ],
                    wrap={1},
                    scroll=True,
                ),
                unsafe_allow_html=True,
            )

restricted = " and ".join(sorted(set(ad.RESTRICTED_COLUMNS.values())))
st.markdown(
    ui.panel(
        "Sources and reuse",
        '<div class="tr-body"><ul>'
        "<li>Auction data: US Treasury (Fiscal Data, TreasuryDirect). Market and macro data:"
        " Treasury.gov, FRED (St. Louis Fed), New York Fed (including the ACM term premium), CFTC,"
        " Cboe, Bundesbank, Japan Ministry of Finance; investor class allotments from the"
        " Treasury.</li>"
        f"<li>Columns based on data from {escape(restricted)} (the VIX, the VXTLT and the"
        " Baa credit spread) are used by the models but left out of the downloads, because"
        " their providers restrict redistribution.</li>"
        "<li>News indices tested: Economic Policy Uncertainty (Baker, Bloom and Davis),"
        " Geopolitical Risk (Caldara and Iacoviello), Daily News Sentiment (San Francisco Fed)."
        "</li>"
        "<li>Dates are New York dates; amounts are in dollars, rates in %, the tail in basis"
        " points.</li></ul></div>",
    ),
    unsafe_allow_html=True,
)

# --- Les taux du jour, qui servent aux prévisions ------------------------------------------
market = ad.market_snapshot(ui.parquet("market.parquet", folder="clean"))
market_rows = [
    [
        escape(row.label),
        en(row.value, 2) + ("%" if row.unit == "bp" else ""),
        ui.signed_number(row.change, 0 if row.unit == "bp" else 2, f" {row.unit}"),
    ]
    for row in market.itertuples()
]
when = ui.day_en(market["date"].max()) if not market.empty else "–"
st.markdown(
    ui.panel(
        "Market today",
        ui.table(["Series", "Level", "Change"], market_rows, right={1, 2}, wrap={0}),
        f"Close of {when}; change since the previous close (1 bp = 0.01 percentage point).",
    ),
    unsafe_allow_html=True,
)

# --- Le rapport de qualité complet, à la demande ---------------------------------------------
if st.toggle("Show the full data quality report", key="quality_report"):
    ui.embed("qualite")

ui.next_step(
    "vues/accueil.py",
    "This week",
    "Back to the upcoming auctions and their forecast.",
)
