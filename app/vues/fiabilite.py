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
from tresor import rules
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
live_score = ad.live_record(live)
totals = live_score[["wins", "losses", "ties"]].sum()

# --- La réponse, en une phrase et quatre chiffres ------------------------------------------
if coupons is not None:
    answer = (
        f"{ui.words('Partly. ', '')}<b>Weaker</b> calls on notes and bonds came true"
        f" {en(coupons['weak_then_below'] * 100, 0)}% of the time, against"
        f" {en(coupons['base_rate_below'] * 100, 0)}% for all auctions. Too small an edge to"
        " trade."
    )
else:
    answer = "The track record appears once the tests have been run."
ui.page_header("Does it work?", answer)

tiles = []
if coupons is not None:
    tiles.append(
        (
            f"{en(coupons['weak_then_below'] * 100, 0)}%",
            "of <b>weaker</b> calls came true, notes and bonds",
        )
    )
tiles += [
    (
        en(-facts["r2_coupons"] * 100, 0, sign=True, suffix="%"),
        "squared error against the usual level, notes and bonds"
        f" ({en(-facts['r2_bills'] * 100, 0, sign=True)}% for bills)",
    ),
    (
        "–".join(en(int(totals[name]), 0) for name in ("wins", "losses", "ties")),
        "live since November 2026: forecast closer, usual closer, ties",
    ),
    (
        f"{en(facts['strategy_bp'], 1, sign=True)} bp",
        "per trade after costs, 2020-2026: no money to be made",
    ),
]
st.markdown(
    ui.panel(
        "The answer in four numbers",
        ui.stats(tiles),
        "Tests on auctions the models had never seen.",
    ),
    unsafe_allow_html=True,
)

# --- Le signal, catégorie par catégorie -----------------------------------------------------
table = ad.signal_record_table(ad.signal_track_record(backtest))
rows = [
    [
        escape(ad.FAMILY_LABELS.get(item.family, item.family)),
        ui.demand_tag(item.signal),
        f"<b>{en(item.share * 100, 0)}%</b> of {en(item.cases, 0)}" if item.cases else "–",
        f"{en(item.base * 100, 0)}%",
    ]
    for item in table.itertuples()
]
signal_side, rule_side = st.columns(2, gap="medium")
signal_side.markdown(
    ui.panel(
        "How often a call came true",
        ui.table(
            ["Securities", "Call", "Came true", "All auctions"],
            rows,
            right={2, 3},
            wrap={0},
        ),
        "Tests 2014-2026.",
        [
            f"<b>Call</b>: made when the forecast is at least {en(SIGNAL_THRESHOLD, 2)} away from"
            " the usual level.",
            "<b>Came true</b>: the bid-to-cover landed on the announced side of its usual level"
            " (below for <i>weaker</i>, above for <i>stronger</i>), by any amount.",
            "<b>All auctions</b>: how often any auction lands on that side.",
        ],
    ),
    unsafe_allow_html=True,
)

# --- Une règle plus dure à battre (module rules) ----------------------------------------------
if (ui.OUTPUT_DIR / rules.RULE_FILE).exists():
    harder = ui.csv(rules.RULE_FILE).set_index("family")
    scores = ad.backtest_r2(ui.csv("backtest_metrics.csv")).set_index(["family", "target"])
    with (
        rule_side,
        ui.box(
            "rules",
            "Better than which simple rule?",
            [
                "How much smaller the forecast's squared errors are than those of a simple rule,"
                " 2020-2026. Lines: 90% interval; if it crosses 0, the gain is not proven.",
                "<b>Last-3 average</b>: the usual level shown on the site.",
                "<b>Weighted average</b>: all past auctions of the maturity, recent ones counting"
                " more. Harder to beat; its setting was chosen on 2014-2019 only.",
            ],
        ),
    ):
        figure = go.Figure()
        labels = [ad.FAMILY_LABELS[f] for f in ad.FAMILY_LABELS if f in harder.index]
        families = [f for f in ad.FAMILY_LABELS if f in harder.index]
        for name, colour, values in (
            ("Last-3 average", ui.SERIES[0],
             [scores.loc[(f, "btc"), ["r2_vs_mean3", "r2_ci_low", "r2_ci_high"]]
              for f in families]),
            ("Weighted average (harder)", ui.SERIES[1],
             [harder.loc[f, ["model_vs_rule", "ci_low", "ci_high"]] for f in families]),
        ):  # fmt: skip
            points = [[float(v) * 100 for v in row] for row in values]
            figure.add_bar(
                x=labels, y=[p[0] for p in points], name=name, marker_color=colour,
                error_y={"type": "data", "symmetric": False, "color": ui.INK_SOFT, "width": 6,
                         "array": [p[2] - p[0] for p in points],
                         "arrayminus": [p[0] - p[1] for p in points]},
                hovertemplate="%{x}: %{y:.0f}%<extra>" + name + "</extra>",
            )  # fmt: skip
        figure.update_yaxes(ticksuffix="%", title="Errors avoided", zeroline=True)
        figure.update_layout(showlegend=True, barmode="group", bargap=0.45, bargroupgap=0.08)
        ui.chart(figure, height=250)
        if "nominal_coupon" in harder.index and harder.loc["nominal_coupon", "ci_low"] <= 0:
            ui.small("Bills: solid. Notes and bonds: not proven against the harder rule.")

# --- Les fourchettes : la prévision dit aussi son incertitude --------------------------------
# Évaluées à partir de 2017 : avant, la fenêtre de 3 ans d'erreurs passées n'est pas pleine.
RANGE_START = pd.Timestamp("2017-01-01")
ranges = ui.backtest_ranges()
ranges = ranges[ranges["auction_date"] >= RANGE_START]
if not ranges.empty:
    by_family = iv.coverage(ranges).set_index("family")
    by_year = iv.coverage(ranges.assign(year=ranges["auction_date"].dt.year), ["family", "year"])
    live_ranges = ui.live_ranges()
    target = en(iv.LEVEL * 100, 0)
    tiles = [
        (
            f"{en(by_family.loc[family, 'coverage'] * 100, 0)}%",
            f"of {escape(label.lower())} inside the range"
            f" (±{en(by_family.loc[family, 'width'] / 2, 2)} on average)",
        )
        for family, label in ad.FAMILY_LABELS.items()
        if family in by_family.index
    ]
    if not live_ranges.empty:
        tiles.append(
            (
                f"{en(int(live_ranges['inside'].sum()), 0)} of {en(len(live_ranges), 0)}",
                "live auctions inside",
            )
        )
    range_side, chance_side = st.columns(2, gap="medium")
    with (
        range_side,
        ui.box(
            "ranges",
            "Do results land inside the range?",
            [
                "Each forecast comes with a <b>likely range</b>: the forecast plus or minus the"
                f" error the model stayed under {target}% of the time over the 3 previous years,"
                " for the same maturity (a method called <i>split conformal prediction</i>).",
                "Tested like the forecasts: each quarter's ranges use only earlier errors, then we"
                " count how often the real result landed inside.",
                "The line should sit near the dotted target: above it, the ranges are a bit wide;"
                " below, too narrow.",
            ],
        ),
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
        figure.add_scatter(
            x=[by_year["year"].min(), by_year["year"].max()], y=[iv.LEVEL * 100] * 2,
            mode="lines", name=f"Target {target}%", hoverinfo="skip",
            line={"color": ui.MUTED, "dash": "dot", "width": 1.5},
        )  # fmt: skip
        figure.update_yaxes(title="Inside (%)", range=[50, 100])
        figure.update_xaxes(dtick=1)
        figure.update_layout(showlegend=True)
        ui.chart(figure, height=280)
    with (
        chance_side,
        ui.box(
            "chances",
            "Does “7 in 10” happen 7 times in 10?",
            [
                "Each dot groups the auctions that got a similar chance of below-usual demand:"
                " announced chance across, how often it happened up.",
                "On the dotted diagonal, the chances are honest. Small dots: few auctions.",
                "Tested with only the errors known at the time, 2017-2026.",
            ],
        ),
    ):
        chances = ui.backtest_chances()
        chances = chances[chances["auction_date"] >= RANGE_START]
        groups = ad.calibration(chances)
        figure = go.Figure()
        figure.add_scatter(x=[0, 100], y=[0, 100], mode="lines", name="Perfectly honest",
                           line={"color": ui.MUTED, "dash": "dot", "width": 1})  # fmt: skip
        for family, colour in zip(ad.FAMILY_LABELS, ui.SERIES, strict=False):
            part = groups[groups["family"] == family]
            figure.add_scatter(
                x=part["said"] * 100, y=part["happened"] * 100, mode="markers",
                name=ad.FAMILY_LABELS[family], customdata=part["auctions"],
                marker={"color": colour, "size": (part["auctions"] ** 0.5).clip(7, 24),
                        "line": {"color": ui.CARD, "width": 2}},
                hovertemplate="said %{x:.0f}%, happened %{y:.0f}%"
                " (%{customdata} auctions)<extra></extra>",
            )  # fmt: skip
        figure.update_xaxes(title="Announced chance (%)", range=[0, 100])
        figure.update_yaxes(title="Happened (%)", range=[0, 100])
        figure.update_layout(showlegend=True)
        ui.chart(figure, height=375)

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


def correction_note() -> str:
    """La part des dealers des notes et bonds, ramenée vers le niveau habituel (module rules)."""
    if not (ui.OUTPUT_DIR / rules.CORRECTIONS_FILE).exists():
        return ""
    table = ui.csv(rules.CORRECTIONS_FILE)
    return "".join(
        f"<br><b>{escape(ad.TARGET_LABELS[row.target].capitalize())},"
        f" {escape(ad.FAMILY_LABELS[row.family].lower())}</b>: the raw models overreach, so new"
        " forecasts are pulled toward the usual level. In tests this takes the score from"
        f" {en(row.r2_raw * 100, 0, sign=True)}% to {en(row.r2_corrected * 100, 0)}%: no better"
        " than the simple rule, but no longer worse."
        for row in table[table["applied"].astype(bool)].itertuples()
    )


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
            "Errors avoided against the last-3 average. Green: better; red: worse; grey: no"
            " clear difference (90% confidence)." + correction_note(),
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
    "One real auction, told in five scenes.",
)
