"""Page « Does it work? » : la réponse d'abord (fiabilité du signal, erreurs, direct), puis le
détail pour qui le cherche (scores des modèles, historique, mesures).

Elle réunit ce qui était sur cinq pages : la fiabilité du signal (ancienne page « Upcoming
auctions »), le suivi en direct (« Live track record »), les scores (« Model performance »),
l'historique (« History ») et la carte des scores de l'accueil.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tresor import app_data as ad
from tresor import app_ui as ui
from tresor import intervals as iv
from tresor.config import SIGNAL_THRESHOLD
from tresor.formats import en

backtest = ui.parquet("backtest_predictions.parquet")
record = ad.signal_track_record(backtest).set_index("family")
facts = ad.key_facts(
    ui.csv("backtest_metrics.csv"), ui.csv("strategy_summary.csv"), ui.csv("quintiles.csv")
)
coupons = record.loc["nominal_coupon"] if "nominal_coupon" in record.index else None
tracking = ui.parquet("live_tracking.parquet")
live = ad.live_results(tracking, "btc")
wins = sum(
    ad.closer(e, b, 2) == ad.FORECAST
    for e, b in zip(live["error"], live["bench_error"], strict=True)
)

# --- La réponse, en une phrase et quatre chiffres ------------------------------------------
if coupons is not None:
    answer = (
        f"Partly. For notes and bonds, when CoverCast says <b>weaker</b>, demand does come in"
        f" below its usual level {en(coupons['weak_then_below'] * 100, 0)}% of the time,"
        f" against {en(coupons['base_rate_below'] * 100, 0)}% for any auction. That is a real"
        " edge, but not one you can trade on."
    )
else:
    answer = "The track record appears once the tests have been run."
ui.page_header("Does it work?", answer)

tiles = []
if coupons is not None:
    tiles.append(
        (
            f"{en(coupons['weak_then_below'] * 100, 0)}%",
            "of <b>weaker</b> calls came true for notes and bonds (vs"
            f" {en(coupons['base_rate_below'] * 100, 0)}% for any auction), tests 2014-2026",
        )
    )
tiles += [
    (
        en(-facts["r2_coupons"] * 100, 0, sign=True, suffix="%"),
        "forecast error vs the simple rule (same as the last 3 auctions), notes and bonds,"
        f" 2020-2026 ({en(-facts['r2_bills'] * 100, 0, sign=True)}% for bills)",
    ),
    (
        f"{en(wins, 0)} of {en(len(live), 0)}",
        "live auctions since November 2026 where the forecast landed closer than the simple rule",
    ),
    (
        f"{en(facts['strategy_bp'], 1, sign=True)} bp",
        "per trade after costs for a strategy following the signal: the market already"
        " prices most of it",
    ),
]
st.markdown(
    ui.panel(
        "The answer in four numbers",
        ui.stats(tiles),
        "Tests: every quarter since 2014, models learn only from the past and are judged on the"
        " next quarter's auctions, which they have never seen.",
    ),
    unsafe_allow_html=True,
)

# --- Le signal, catégorie par catégorie -----------------------------------------------------
table = ad.signal_record_table(ad.signal_track_record(backtest))
rows = [
    [
        escape(ad.FAMILY_LABELS.get(item.family, item.family)),
        ui.demand_tag(item.signal),
        en(item.cases, 0),
        f"{en(item.right, 0)} ({en(item.share * 100, 0)}%)" if item.cases else "–",
        f"{en(item.base * 100, 0)}%",
    ]
    for item in table.itertuples()
]
st.markdown(
    ui.panel(
        "How often the signal came true",
        ui.table(
            ["Securities", "Signal", "Times given", "Came true", "Any auction"],
            rows,
            right={2, 3, 4},
        ),
        "Out-of-sample tests 2014-2026. <b>Any auction</b>: how often demand lands on that side"
        " without any signal; the gap between the two columns is what CoverCast adds.",
        [
            "<b>Came true</b>: the bid-to-cover landed on the announced side of its usual level"
            " (below for <i>weaker</i>, above for <i>stronger</i>), by any amount.",
            "The signal describes expected demand at the auction, not where yields will go.",
        ],
    ),
    unsafe_allow_html=True,
)

# --- Les fourchettes : la prévision dit aussi son incertitude --------------------------------
# Évaluées à partir de 2017 : avant, la fenêtre de 3 ans d'erreurs passées n'est pas pleine.
RANGE_START = pd.Timestamp("2017-01-01")
ranges = ui.backtest_ranges()
ranges = ranges[ranges["auction_date"] >= RANGE_START]
if not ranges.empty:
    by_family = iv.coverage(ranges).set_index("family")
    by_year = iv.coverage(ranges.assign(year=ranges["auction_date"].dt.year), ["family", "year"])
    live_ranges = ad.live_ranges(tracking, backtest)
    target = en(iv.LEVEL * 100, 0)
    tiles = [
        (
            f"{en(by_family.loc[family, 'coverage'] * 100, 0)}%",
            f"of {escape(label.lower())} results fell inside the range (target {target}%),"
            f" 2017-2026; typical range ±{en(by_family.loc[family, 'width'] / 2, 2)}",
        )
        for family, label in ad.FAMILY_LABELS.items()
        if family in by_family.index
    ]
    if not live_ranges.empty:
        tiles.append(
            (
                f"{en(int(live_ranges['inside'].sum()), 0)} of {en(len(live_ranges), 0)}",
                "live auctions since November 2026 inside their range",
            )
        )
    with ui.box(
        "ranges",
        "How sure is a forecast?",
        [
            "Each forecast comes with a <b>likely range</b>: the forecast plus or minus the"
            f" error the model stayed under {target}% of the time over the 3 previous years,"
            " for the same maturity (a method called <i>split conformal prediction</i>).",
            "Tested like the forecasts: each quarter's ranges use only earlier errors, then we"
            " count how often the real result landed inside.",
            "The line should sit near the dotted target: above it, the ranges are a bit wide;"
            " below, too narrow.",
        ],
    ):
        st.markdown(ui.stats(tiles, three=len(tiles) == 3), unsafe_allow_html=True)
        figure = go.Figure()
        for family, colour in zip(ad.FAMILY_LABELS, ui.SERIES, strict=False):
            part = by_year[by_year["family"] == family]
            figure.add_scatter(
                x=part["year"], y=part["coverage"] * 100, mode="lines+markers",
                name=ad.FAMILY_LABELS[family], line={"color": colour, "width": 2},
                marker={"size": 8, "color": colour, "line": {"color": ui.CARD, "width": 2}},
                customdata=part["auctions"],
                hovertemplate="%{x}: %{y:.0f}% inside (%{customdata} auctions)<extra></extra>",
            )  # fmt: skip
        figure.add_hline(
            y=iv.LEVEL * 100, line={"color": ui.MUTED, "dash": "dot", "width": 1},
            annotation_text=f"target {target}%", annotation_position="bottom right",
        )  # fmt: skip
        figure.update_yaxes(title="Results inside the range (%)", range=[50, 100])
        figure.update_xaxes(dtick=1)
        figure.update_layout(showlegend=True)
        ui.chart(figure, height=300)
        if "nominal_coupon" in by_family.index:
            half = en(by_family.loc["nominal_coupon", "width"] / 2, 2)
            ui.small(
                f"For notes and bonds the range (±{half} on average) is wider than the"
                f" ±{en(SIGNAL_THRESHOLD, 2)} signal threshold: a <b>weaker</b> call tilts the"
                " odds, it does not promise a weak auction."
            )

# --- Le direct : la preuve hors de tout test ------------------------------------------------
st.subheader("Live results")
ui.embed("suivi")

# --- Pour aller plus loin : chaque partie ne se calcule qu'à la demande -----------------------
st.subheader("For experts")
EXPERT = {
    "scores": "Accuracy on each measure",
    "models": "Models, drivers and trading test",
    "history": "Every past auction",
}
choice = st.segmented_control(
    "Show", list(EXPERT), format_func=EXPERT.get, key="expert_part",
    help="Each part opens on demand.",
)  # fmt: skip
if choice == "scores":
    card = ad.scorecard(ui.csv("backtest_metrics.csv")).set_index(["family", "target"])
    cells = ["<div></div>"] + [
        f'<div class="tr-colhead">{escape(label)}</div>' for label in ad.FAMILY_LABELS.values()
    ]
    for target, label in ad.TARGET_LABELS.items():
        cells.append(f'<div class="tr-label">{escape(label)}</div>')
        for family in ad.FAMILY_LABELS:
            if (family, target) not in card.index:
                cells.append('<div class="tr-cell tr-unclear">–</div>')
                continue
            score = card.loc[(family, target)]
            value = en(score["r2_vs_mean3"] * 100, 0, sign=True) + "%"
            cells.append(f'<div class="tr-cell tr-{score["verdict"]}">{value}</div>')
    st.markdown(
        ui.panel(
            "Accuracy on each measure (5-model average, 2020-2026)",
            f'<div class="tr-grid">{"".join(cells)}</div>',
            "How much smaller the squared forecast error is than with the simple rule. Green:"
            " better with 90% confidence; red: worse; grey: no clear difference. The signal"
            " uses the bid-to-cover only.",
        ),
        unsafe_allow_html=True,
    )
elif choice == "models":
    ui.embed("backtest")
elif choice == "history":
    ui.embed("explorer")

ui.next_step(
    "vues/methodologie.py",
    "How it works",
    "Where the data comes from, how the models are tested, and the limits.",
)
