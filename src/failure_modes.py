"""Where the model fails: out-of-fold residuals by group (`make failure-modes`).

Run it with `python src/failure_modes.py`, after `make model`. Reads only the model's
out-of-fold predictions for June, so it never looks at September.

In:  results/predictions.csv        (from src/model.py: one out-of-fold prediction per June listing)
Out: results/residuals_by_group.csv  group_type, group, listings, mean_residual (+ low, high), mae (+ low, high),
                                     mean_actual, mean_predicted, interval_excludes_0
     reports/figures/residuals_by_group.png
     results/metrics.json → "failure" (the same numbers, for the report's {{...}} placeholders;
                                       the "build" and "test" blocks are kept)

Population: the June 15, 2026 listings the finding uses (always_unavailable == 0), every one
predicted by a model that never saw its host. Nothing here describes other listings or months.

residual = actual - predicted, so a positive mean residual means the model guesses too
low for that group, and a negative one too high. mae is the mean absolute residual.

The groups: room type, host size (listings per host), the 10 largest neighbourhoods
(as asked in #29), and the predicted share in fifths. Residuals are grouped by the
prediction, not by the actual share (Week 11: plot residuals against fitted values):
grouped by the actual share, any imperfect model looks too high for the low groups and
too low for the high ones, whatever its real errors.

Every group gets a 95% interval, resampling hosts as model.py does (Week 9, p. 46), and
the number of groups compared is printed and stored (Week 9, block 6): with about 20
groups, about one interval misses zero by chance alone. Groups with fewer than
MIN_LISTINGS listings are kept in the CSV but get no interval and stay out of the figure.

It also stores where the variation in the actual share sits (metrics.json → failure →
variation): how much lies between room types, between neighbourhoods, and how well a
listing is matched by its host's other listings.

This shows where the errors are. Why they are there is not tested here.
"""
import json
import re
import sys

import matplotlib
matplotlib.use("Agg")  # write files only, never open a window: works in a fresh environment
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import paths  # noqa: E402  (src/paths.py)

PREDICTIONS = paths.ROOT / "results" / "predictions.csv"
METRICS = paths.ROOT / "results" / "metrics.json"
OUT_CSV = paths.ROOT / "results" / "residuals_by_group.csv"
OUT_FIGURE = paths.ROOT / "reports" / "figures" / "residuals_by_group.png"

SEED = 5110          # the same seed and resample count as model.py
N_RESAMPLES = 2000
MIN_LISTINGS = 30    # smaller groups: listed, but no interval and not drawn
HOST_SIZES = ([0, 1, 5, 20, float("inf")], ["1 listing", "2-5", "6-20", "21 or more"])
PREDICTED_FIFTHS = ["Q1", "Q2", "Q3", "Q4", "Q5"]  # Q1: the lowest fifth of predictions
N_NEIGHBOURHOODS = 10

if not PREDICTIONS.exists():
    sys.exit(f"{PREDICTIONS.relative_to(paths.ROOT).as_posix()} not found. Run make model first.")
p = pd.read_csv(PREDICTIONS)
assert p["listing_id"].is_unique, "a listing appears twice in predictions.csv"
p["abs_residual"] = p["residual"].abs()
p["predicted_fifth"] = pd.qcut(p["predicted"], 5, labels=PREDICTED_FIFTHS)
rng = np.random.default_rng(SEED)


def host_bootstrap(group, columns):
    """95% percentile interval of the per-listing mean of each column, resampling hosts.

    A host's listings move together, so they are drawn together (Week 9, p. 46).
    Returns {column: (low, high)}.
    """
    hosts = group.groupby("host_id")[columns].agg(["sum", "count"])
    picks = rng.integers(0, len(hosts), size=(N_RESAMPLES, len(hosts)))
    out = {}
    for c in columns:
        means = (hosts[(c, "sum")].to_numpy()[picks].sum(axis=1)
                 / hosts[(c, "count")].to_numpy()[picks].sum(axis=1))
        out[c] = tuple(float(x) for x in np.percentile(means, [2.5, 97.5]))
    return out


largest = p["neighbourhood"].value_counts().index[:N_NEIGHBOURHOODS]
ranges = p.groupby("predicted_fifth", observed=True)["predicted"].agg(["min", "max"])
groupings = {
    # group_type: (title for the figure, the group of each listing, the order of the groups)
    "room_type": ("Room type", p["room_type"], p["room_type"].value_counts().index),
    "host_size": ("Host size (listings per host)",
                  pd.cut(p["host_listings"], HOST_SIZES[0], labels=HOST_SIZES[1]), HOST_SIZES[1]),
    "neighbourhood": (f"The {N_NEIGHBOURHOODS} largest neighbourhoods",
                      p["neighbourhood"].where(p["neighbourhood"].isin(largest)), largest),
    "predicted_fifth": ("Predicted share, in fifths of listings", p["predicted_fifth"], PREDICTED_FIFTHS),
}

rows = []
for group_type, (_, group_of, order) in groupings.items():
    for group in order:
        g = p[group_of == group]
        row = {"group_type": group_type, "group": group, "listings": len(g),
               "mean_residual": g["residual"].mean(), "mean_residual_low": np.nan, "mean_residual_high": np.nan,
               "mae": g["abs_residual"].mean(), "mae_low": np.nan, "mae_high": np.nan,
               "mean_actual": g["actual"].mean(), "mean_predicted": g["predicted"].mean(),
               "interval_excludes_0": pd.NA}
        if len(g) >= MIN_LISTINGS:
            ci = host_bootstrap(g, ["residual", "abs_residual"])
            row["mean_residual_low"], row["mean_residual_high"] = ci["residual"]
            row["mae_low"], row["mae_high"] = ci["abs_residual"]
            row["interval_excludes_0"] = bool(ci["residual"][0] > 0 or ci["residual"][1] < 0)
        rows.append(row)
table = pd.DataFrame(rows)
compared = table[table["listings"] >= MIN_LISTINGS]
OUT_CSV.parent.mkdir(exist_ok=True)
table.round(4).to_csv(OUT_CSV, index=False)


# The same numbers in metrics.json, so the report can quote them, e.g.
# {{failure.neighbourhood.beacon_hill.mean_residual:+.1%}} or {{failure.overall.groups_compared}}.
def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower().replace("%", "pct")).strip("_")


def num(x):
    return None if pd.isna(x) else float(x)


failure = {"overall": {
    "listings": int(len(p)),
    "mae": float(p["abs_residual"].mean()),
    "rmse": float(np.sqrt((p["residual"] ** 2).mean())),
    "actual_sd": float(p["actual"].std()),
    "predicted_sd": float(p["predicted"].std()),
    "predicted_min": float(p["predicted"].min()),
    "predicted_max": float(p["predicted"].max()),
    "below_zero": int((p["predicted"] < 0).sum()),   # a share can't be below 0
    "above_one": int((p["predicted"] > 1).sum()),    # or above 1
    "corr_residual_predicted": float(p["residual"].corr(p["predicted"])),
    "corr_residual_actual": float(p["residual"].corr(p["actual"])),  # why we don't group by the actual share
    "groups_compared": int(len(compared)),
    "groups_interval_excludes_0": int(compared["interval_excludes_0"].sum()),
    "min_listings": MIN_LISTINGS,
}}
for row in rows:
    entry = {"group": str(row["group"]), "listings": int(row["listings"])}
    for k in ["mean_residual", "mean_residual_low", "mean_residual_high", "mae", "mae_low", "mae_high",
              "mean_actual", "mean_predicted"]:
        entry[k] = num(row[k])
    entry["interval_excludes_0"] = None if pd.isna(row["interval_excludes_0"]) else bool(row["interval_excludes_0"])
    if row["group_type"] == "predicted_fifth":
        entry["predicted_from"] = float(ranges.loc[row["group"], "min"])
        entry["predicted_to"] = float(ranges.loc[row["group"], "max"])
    failure.setdefault(row["group_type"], {})[slug(row["group"])] = entry


# Where the variation in the actual share sits (for the Limits section). For room type and
# neighbourhood: the share of the variance that lies between groups, i.e. R² when every listing is
# predicted by its group's mean. For hosts: listings of hosts with 2+ listings, each predicted by the
# mean of the host's OTHER listings, so no listing predicts itself. A description, not a model: host
# identity can't be a feature, because the folds test on hosts the model has never seen.
def between_share(column):
    group_mean = p.groupby(column)["actual"].transform("mean")
    return float(1 - ((p["actual"] - group_mean) ** 2).sum() / ((p["actual"] - p["actual"].mean()) ** 2).sum())


by_host = p.groupby("host_id")["actual"]
siblings = by_host.transform("count")
shared = p[siblings >= 2]
others_mean = (by_host.transform("sum") - p["actual"])[siblings >= 2] / (siblings[siblings >= 2] - 1)
failure["variation"] = {
    "room_type": between_share("room_type"),
    "neighbourhood": between_share("neighbourhood"),
    "host_others_r2": float(1 - ((shared["actual"] - others_mean) ** 2).sum()
                           / ((shared["actual"] - shared["actual"].mean()) ** 2).sum()),
    "host_others_listings": int(len(shared)),
    "host_others_hosts": int(shared["host_id"].nunique()),
}

metrics = json.loads(METRICS.read_text(encoding="utf-8")) if METRICS.exists() else {}
metrics["failure"] = failure
METRICS.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

o = failure["overall"]
print(f"{len(p):,} June listings, out-of-fold predictions. MAE {o['mae']:.3f}, RMSE {o['rmse']:.3f}. "
      f"Spread of the actual share (sd) {o['actual_sd']:.3f}, of the predictions {o['predicted_sd']:.3f}.")
print(f"Predictions run from {o['predicted_min']:.2f} to {o['predicted_max']:.2f}: "
      f"{o['below_zero']} below 0, {o['above_one']} above 1.")
print(f"Residual vs prediction: r = {o['corr_residual_predicted']:+.3f}; "
      f"vs actual share: r = {o['corr_residual_actual']:+.3f} (built in, so not used for grouping).")
v = failure["variation"]
print(f"Variance between room types {v['room_type']:.1%}, between neighbourhoods {v['neighbourhood']:.1%}. "
      f"A listing predicted by its host's other listings ({v['host_others_listings']:,} listings, "
      f"{v['host_others_hosts']:,} hosts): R² {v['host_others_r2']:.2f}.")
print(f"{o['groups_compared']} groups compared (>= {MIN_LISTINGS} listings); "
      f"{o['groups_interval_excludes_0']} have a mean-residual interval that excludes 0 "
      f"(about {o['groups_compared'] * 0.05:.0f} expected by chance alone).\n")
with pd.option_context("display.width", 220):
    shown = table.drop(columns=["mae_low", "mae_high"])
    print(shown.assign(**{c: shown[c].round(3) for c in
                          ["mean_residual", "mean_residual_low", "mean_residual_high", "mae", "mean_actual",
                           "mean_predicted"]}).to_string(index=False))


# The figure: one panel per grouping; for each group its mean residual and 95% interval.
INK, GRID, MARK = "#666666", "#e7e7e7", "#257de0"  # dataviz default: secondary ink, hairline, slot 1


def label(group_type, group, n):
    if group_type == "predicted_fifth":
        lo, hi = ranges.loc[group, "min"], ranges.loc[group, "max"]
        return f"{group}: {lo:.2f} to {hi:.2f} (n={n:,})"
    return f"{group} (n={n:,})"


fig, axes = plt.subplots(2, 2, figsize=(13, 9), sharex=True)
for ax, (group_type, (title, _, _)) in zip(axes.flat, groupings.items()):
    t = compared[compared["group_type"] == group_type].iloc[::-1]
    y = np.arange(len(t))
    ax.hlines(y, t["mean_residual_low"], t["mean_residual_high"], color=MARK, linewidth=2)
    ax.plot(t["mean_residual"], y, "o", color=MARK, markersize=8,
            markeredgecolor="white", markeredgewidth=2)
    ax.set_yticks(y, [label(group_type, g, n) for g, n in zip(t["group"], t["listings"])])
    ax.axvline(0, color="#333333", linewidth=1)
    dropped = (table["group_type"] == group_type) & (table["listings"] < MIN_LISTINGS)
    note = "" if not dropped.any() else "  (not shown: " + ", ".join(
        f"{g}, n={n}" for g, n in zip(table.loc[dropped, "group"], table.loc[dropped, "listings"])) + ")"
    ax.set_title(title + note, loc="left", fontsize=11, color="#333333")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK, labelsize=8)
for ax in axes[1]:
    ax.set_xlabel("Mean residual = actual − predicted share (right of 0: guessed too low)", color=INK)
fig.text(0.01, 0.005, f"Dot: mean residual of the group; line: 95% interval, resampling hosts ({N_RESAMPLES:,} draws). "
         f"{o['groups_compared']} groups compared, so about {o['groups_compared'] * 0.05:.0f} interval may miss 0 by chance. "
         "Out-of-fold predictions, June 15, 2026.", fontsize=8, color=INK)
OUT_FIGURE.parent.mkdir(parents=True, exist_ok=True)
fig.tight_layout(rect=(0, 0.02, 1, 1))
fig.savefig(OUT_FIGURE, dpi=150)
plt.close(fig)
print(f"\n{OUT_CSV.relative_to(paths.ROOT).as_posix()}, {OUT_FIGURE.relative_to(paths.ROOT).as_posix()}, "
      f"results/metrics.json -> failure")
