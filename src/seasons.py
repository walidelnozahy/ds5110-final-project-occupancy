"""Unavailable share by calendar month, for both snapshots, with host-resampled intervals.

Run it with `python src/seasons.py`, after load_db.py, clean.py and features.py
have run on both snapshots (`--snapshot 2026-09-19` for September). Not used in
the model: it describes the outcome, for the Methods, Results, September and
Limits sections.

In:  data/derived/<snapshot>/clean.db                (calendar, from src/clean.py)
     data/derived/<snapshot>/listings_model.parquet  (host_id and always_unavailable, from src/features.py)
Out: results/seasons.csv                 snapshot, month, nights_ahead, mean, low, high, listings
     reports/figures/seasons_by_month.png

Same listings as the finding: those with at least one open night (the ones
unavailable every night look blocked by the host, not booked). Each listing gets
one share per month: its unavailable nights in that month over its nights in
that month. A month's mean is the mean over listings, like the finding.

The 95% intervals resample hosts, like the finding, because one host's listings
move together. It is the method of bootstrap() in src/model.py, copied here
because importing model.py runs the whole model.

In one snapshot, month and distance from the scrape date move together
(reports/audit.md, limit 2): a later month is also further ahead, when fewer of
its nights are booked yet, or open yet. `nights_ahead` says how far ahead a
month's nights are on average. The months both snapshots cover are the same
nights seen from two distances, so the gap between the two curves there is
mostly distance (plus three months of market change), not season.
"""
import sqlite3
import sys

import matplotlib
matplotlib.use("Agg")  # write files only, never open a window: works in a fresh environment
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

import paths  # noqa: E402  (src/paths.py)

SEED = 5110          # the same fixed seed as src/model.py
N_RESAMPLES = 2000   # bootstrap resamples per month, as in src/model.py
MIN_COVERAGE = 0.5   # a month is kept if at least half the snapshot's listings have nights in it
SNAPSHOTS = {paths.BUILD: "June 15, 2026 snapshot", paths.TEST: "September 19, 2026 snapshot"}
OUT_CSV = paths.ROOT / "results" / "seasons.csv"
OUT_FIGURE = paths.ROOT / "reports" / "figures" / "seasons_by_month.png"

# Per listing and month: the unavailable share, the nights, and how far ahead they are on average.
PER_LISTING_MONTH = """
SELECT listing_id,
       substr(date, 1, 7)                             AS month,
       COUNT(*)                                       AS nights,
       AVG(available = 'f')                           AS unavailable_share,
       AVG(julianday(date) - julianday(:scrape_date)) AS days_ahead
FROM calendar
GROUP BY listing_id, month
"""

rng = np.random.default_rng(SEED)


def bootstrap(group):
    """Mean and 95% percentile interval, resampling hosts with replacement (src/model.py)."""
    hosts = group.groupby("host_id")["unavailable_share"].agg(["sum", "count"])
    picks = rng.integers(0, len(hosts), size=(N_RESAMPLES, len(hosts)))
    means = (hosts["sum"].to_numpy()[picks].sum(axis=1)
             / hosts["count"].to_numpy()[picks].sum(axis=1))
    return group["unavailable_share"].mean(), *np.percentile(means, [2.5, 97.5])


def by_month(snapshot):
    """One row per month of one snapshot: snapshot, month, nights_ahead, mean, low, high, listings."""
    clean_db, model_table = paths.derived(snapshot) / "clean.db", paths.derived(snapshot) / "listings_model.parquet"
    for needed in [clean_db, model_table]:
        if not needed.exists():
            sys.exit(f"{needed.relative_to(paths.ROOT).as_posix()} not found. Run load_db.py, clean.py "
                     f"and features.py with --snapshot {snapshot} first.")

    listings = pd.read_parquet(model_table, columns=["listing_id", "host_id", "always_unavailable"])
    finding = listings[listings["always_unavailable"] == 0]
    with sqlite3.connect(clean_db) as con:
        nights = pd.read_sql(PER_LISTING_MONTH, con, params={"scrape_date": snapshot})
    # Inner join: keeps only the finding's listings, and gives each row its host.
    nights = nights.merge(finding[["listing_id", "host_id"]], on="listing_id", validate="many_to_one")

    rows = []
    for month, group in nights.groupby("month"):
        if len(group) < MIN_COVERAGE * len(finding):
            print(f"  {snapshot}: {month} left out, only {len(group):,} of {len(finding):,} listings have nights in it")
            continue
        mean, low, high = bootstrap(group)
        rows.append({"snapshot": snapshot, "month": month,
                     # Over every night of the month, not per listing: weight each listing by its nights.
                     "nights_ahead": np.average(group["days_ahead"], weights=group["nights"]),
                     "mean": mean, "low": low, "high": high, "listings": len(group)})
    return pd.DataFrame(rows)


print("Unavailable share by month, resampling hosts:")
seasons = pd.concat([by_month(snapshot) for snapshot in SNAPSHOTS], ignore_index=True)
OUT_CSV.parent.mkdir(exist_ok=True)
seasons.round(4).to_csv(OUT_CSV, index=False)
print(f"\n{OUT_CSV.relative_to(paths.ROOT).as_posix()}: {len(seasons)} months\n")
print(seasons.assign(nights_ahead=seasons["nights_ahead"].round(0).astype(int),
                     **{c: seasons[c].map("{:.1%}".format) for c in ["mean", "low", "high"]})
      .to_string(index=False))

# The months both snapshots cover: the same nights, seen from two distances ahead.
wide = seasons.pivot(index="month", columns="snapshot", values=["mean", "low", "high", "nights_ahead"]).dropna()
june, september = paths.BUILD, paths.TEST
gap = wide["mean"][september] - wide["mean"][june]
outside = (wide["mean"][september] > wide["high"][june]) | (wide["mean"][september] < wide["low"][june])
print(f"\nMonths in both snapshots ({len(wide)}): September minus June, and how far ahead each saw them")
print(pd.DataFrame({
    "june": wide["mean"][june].map("{:.1%}".format),
    "september": wide["mean"][september].map("{:.1%}".format),
    "gap (points)": (gap * 100).round(1),
    "june days ahead": wide["nights_ahead"][june].round(0).astype(int),
    "september days ahead": wide["nights_ahead"][september].round(0).astype(int),
    "september outside june's interval": outside,
}).to_string())
# No average gap: September is higher in the near months and lower in the far ones, so they cancel.
higher, lower = wide.index[gap > 0], wide.index[gap < 0]
print(f"\nSeptember is higher in {len(higher)} months ({', '.join(higher)}): seen from closer, "
      f"by {gap[gap > 0].min() * 100:.1f} to {gap[gap > 0].max() * 100:.1f} points.")
print(f"September is lower in {len(lower)} months ({', '.join(lower)}): "
      f"by {-gap[gap < 0].max() * 100:.1f} to {-gap[gap < 0].min() * 100:.1f} points.")
print(f"September's mean is outside June's 95% interval in {outside.sum()} of {len(wide)} months.")


# The figure. Left: x = calendar month, as asked. Right: the same points with x = how far
# ahead of the scrape date the month's nights are. If the two snapshots line up better on
# the right, the month pattern on the left is mostly distance ahead, not season.
COLORS = {june: "#257de0", september: "#f47230"}  # categorical slots 1 and 2, validated on white
INK, GRID = "#666666", "#e7e7e7"


def draw(ax, x_of, label_end):
    """One line per snapshot with its 95% band; x_of(rows) gives the x values."""
    for snapshot, label in SNAPSHOTS.items():
        rows = seasons[seasons["snapshot"] == snapshot]
        x = x_of(rows)
        ax.fill_between(x, rows["low"], rows["high"], color=COLORS[snapshot], alpha=0.18, linewidth=0)
        ax.plot(x, rows["mean"], color=COLORS[snapshot], linewidth=2, marker="o", markersize=6,
                markeredgecolor="white", markeredgewidth=1, label=f"{label} (band: 95% interval)")
        if label_end:
            ax.annotate(label.replace(" snapshot", ""), (x.iloc[-1], rows["mean"].iloc[-1]), xytext=(8, 0),
                        textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK, labelsize=8)


fig, (by_month, by_ahead) = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True,
                                         gridspec_kw={"width_ratios": [3, 2]})

first, last = pd.Timestamp(wide.index[0] + "-01"), pd.Timestamp(wide.index[-1] + "-01")
by_month.axvspan(first - pd.Timedelta(days=15), last + pd.Timedelta(days=15), color="#f4f4f4", zorder=0)
by_month.text(first - pd.Timedelta(days=12), 0.99, "months in both snapshots",
              transform=by_month.get_xaxis_transform(), va="top", fontsize=9, color=INK)
draw(by_month, lambda rows: pd.to_datetime(rows["month"] + "-15"), label_end=True)  # the middle of the month
by_month.set_xlim(right=by_month.get_xlim()[1] + 30)  # room for the end labels
by_month.xaxis.set_major_locator(mdates.MonthLocator())
by_month.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
by_month.set_xlabel("Calendar month of the night", color=INK)
by_month.set_ylabel("Share of nights unavailable (mean over listings)", color=INK)
by_month.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
by_month.legend(loc="upper right", frameon=False, fontsize=9, labelcolor=INK)
by_month.set_title("By calendar month", loc="left", fontsize=11, color="#333333")

draw(by_ahead, lambda rows: rows["nights_ahead"], label_end=False)
by_ahead.set_xlabel("Days from the scrape date to the night (month average)", color=INK)
by_ahead.set_title("The same months, by distance from the scrape date", loc="left", fontsize=11, color="#333333")

OUT_FIGURE.parent.mkdir(parents=True, exist_ok=True)
fig.tight_layout()
fig.savefig(OUT_FIGURE, dpi=150)
plt.close(fig)
print(f"\n{OUT_FIGURE.relative_to(paths.ROOT).as_posix()}")
