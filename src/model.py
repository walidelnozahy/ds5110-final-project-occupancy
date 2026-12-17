"""Baseline and improved model, and the finding (`make model`).

In:  data/derived/2026-06-15/listings_model.parquet   (from src/features.py; the build snapshot only)
Out: data/derived/model.joblib              (the locked model, fitted on all June listings; read by src/evaluate.py)
     results/metrics.json → "build"         (scores per model and the finding; a "test" block already there is kept)
     results/predictions.csv                (out-of-fold prediction of the improved model for every June listing in the model)
     reports/figures/residuals.png          (out-of-fold residuals, baseline next to improved)
     reports/model_scores.csv               (cross-validated scores)
     reports/neighbourhood_unavailability.csv  (the finding: mean + 95% bootstrap interval)
     reports/finding.txt                    (the finding in one paragraph)

Outcome: each listing's unavailable share. The 341 listings that are unavailable
every night are left out: they look blocked by the host, not booked
(reports/audit.md, limit 1). The finding says how much they would change it.

The locked model is the improved one. Importing this file runs nothing: src/evaluate.py imports prepare(), build_model()
and bootstrap() to check the locked model on September.
"""
import json

import sys

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold, KFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

import paths  # src/paths.py

matplotlib.use("Agg")  # draw to files only
import matplotlib.pyplot as plt  # noqa: E402  (after choosing the backend)

SEED = 5110          # one fixed seed for every split and resample
N_RESAMPLES = 2000   # bootstrap resamples per neighbourhood
MIN_LISTINGS = 30    # smallest neighbourhood the headline compares (fewer gives a shaky interval)
REPORTS = paths.ROOT / "reports"
RESULTS = paths.ROOT / "results"
FIGURES = REPORTS / "figures"
MODEL_FILE = paths.ROOT / "data" / "derived" / "model.joblib"


def prepare(table):
    """Add the columns the model uses that are not in listings_model.parquet.

    Run it on the whole snapshot table, before the always-unavailable listings are
    taken out, so that June and September get exactly the same columns.
    """
    missing = {"license", "host_is_superhost", "reviews_per_month"} - set(table.columns)
    if missing:
        sys.exit(f"listings_model.parquet has no {', '.join(sorted(missing))}. It was built before these "
                 f"columns were added: run python src/features.py --snapshot <snapshot> first.")
    table = table.copy()
    # The text feature. The same rule for every row, so it learns nothing from the data
    # and can sit outside the pipeline.
    table["description_words"] = table["description"].fillna("").str.split().str.len()
    # How many listings the host has in this snapshot (host size).
    table["host_listings"] = table.groupby("host_id")["listing_id"].transform("count")
    # The model uses host size as three groups, not the count: the count runs from 1 to 227, and
    # a straight line through it is pulled by the one 227-listing host (in the fold that tests
    # on that host, R² fell from -0.02 to -0.12). 1 = a single owner, 2-10 = a small operator,
    # 11+ = a company. Cut points chosen before scoring, and not tuned.
    table["host_size"] = pd.cut(table["host_listings"], [0, 1, 10, np.inf],
                                labels=["1", "2-10", "11+"]).astype(str)
    # Superhost: 1 or 0. A blank (7 hosts in June) means the page showed no badge, so 0.
    table["superhost"] = (table["host_is_superhost"] == "t").astype(int)
    # Licence status: what the host typed, sorted into three groups.
    text = table["license"].fillna("").str.strip().str.lower()
    table["license_status"] = np.select([text == "", text.str.startswith("exempt")],
                                        ["none", "exempt"], default="registered")
    # Room type x size: guests count only for that room type, 0 otherwise, so one more guest can
    # move a private room or hotel room differently from an entire home (Week 10, p. 15).
    # No shared-room version: June has 3 shared rooms, all for 1 guest, so its slope can't be estimated.
    for room, name in [("Private room", "private_room_guests"), ("Hotel room", "hotel_room_guests")]:
        table[name] = table["accommodates"].where(table["room_type"] == room, 0)
    return table


# Missing values (reports/audit.md, "Missingness"):
#   price: missing because a listing with no open dates gets no quote, so the gap is
#     tied to the outcome. Median fill, and NO missing flag: the flag would hand the
#     model a symptom of the answer (Week 8: a flag is fair only if the same gaps
#     happen at prediction time for real-world reasons).
#   bedrooms, rating: gaps that new listings have too (bedrooms left blank, no reviews
#     yet), so median fill plus a missing flag.
#   minimum_nights: 1 listing whose minimum over 365 nights was set to missing.
# Every imputer learns its median from the training folds only, because it is inside the pipeline.
def build_model(with_price=True, improved=False):
    parts = [
        ("gaps_flagged", SimpleImputer(strategy="median", add_indicator=True),
         ["bedrooms", "review_scores_rating"]),
        ("min_nights", SimpleImputer(strategy="median"), ["minimum_nights"]),
        ("as_is", "passthrough", ["accommodates", "no_max_limit", "number_of_reviews", "description_words"]),
        # k - 1 columns for k categories (Week 11, p. 8), so each coefficient can be read
        # against the dropped category.
        ("categories", OneHotEncoder(drop="first", handle_unknown="ignore"), ["room_type", "neighbourhood"]),
    ]
    if with_price:
        parts.insert(0, ("price", SimpleImputer(strategy="median"), ["price"]))
    if improved:
        # The improvement (#28): host size, reviews per month, superhost, licence status and the
        # room type x size interaction. None has gaps: prepare() fills them on rules that also hold at
        # prediction time, so no imputer. instant_bookable is left out: it is blank in both snapshots.
        parts += [
            ("improvement", "passthrough", ["reviews_per_month", "superhost",
                                            "private_room_guests", "hotel_room_guests"]),
            # Fixed category order so the first one is always the dropped one: each coefficient
            # reads "compared with a single-owner host" / "compared with a listing that shows no licence".
            ("host_size", OneHotEncoder(categories=[["1", "2-10", "11+"]], drop="first"), ["host_size"]),
            ("licence", OneHotEncoder(categories=[["none", "exempt", "registered"]], drop="first"),
             ["license_status"]),
        ]
    return Pipeline([("prepare", ColumnTransformer(parts)), ("regression", LinearRegression())])


# Split by host: one host's listings (e.g. dozens of near-identical company flats)
# are never in training and test at the same time.
folds = GroupKFold(n_splits=5, shuffle=True, random_state=SEED)


def score(name, model, data, cv):
    groups = data["host_id"] if isinstance(cv, GroupKFold) else None
    scores = cross_validate(model, data, data["unavailable_share"], groups=groups, cv=cv,
                            scoring={"r2": "r2", "mae": "neg_mean_absolute_error"})
    return {"model": name,
            "r2_mean": scores["test_r2"].mean(), "r2_sd": scores["test_r2"].std(),
            "mae_mean": -scores["test_mae"].mean(), "mae_sd": scores["test_mae"].std()}


def out_of_fold(model, data):
    """Predict every listing with a model fitted on the other four host folds.

    Same folds as score(), so these predictions give the same R² and MAE per fold.
    """
    predicted = pd.Series(np.nan, index=data.index)
    fold = pd.Series(-1, index=data.index)
    for number, (train, test) in enumerate(folds.split(data, groups=data["host_id"])):
        fitted = clone(model).fit(data.iloc[train], data["unavailable_share"].iloc[train])
        predicted.iloc[test] = fitted.predict(data.iloc[test])
        fold.iloc[test] = number
    return predicted, fold


# The finding: mean unavailable share per neighbourhood, with a 95% bootstrap interval.
rng = np.random.default_rng(SEED)


def bootstrap(group):
    """Mean and 95% percentile interval, resampling hosts with replacement.

    Returns {"mean", "low", "high", "listings"}.

    One host's listings move together (one company can own 40% of a neighbourhood),
    so they are drawn together (Week 9, p. 46: resample the unit that was sampled),
    for the same reason the model splits by host.
    """
    # 1. One row per host: the sum of their listings' shares, and how many listings they have.
    hosts = group.groupby("host_id")["unavailable_share"].agg(["sum", "count"])
    # 2. Each resample draws as many hosts as there are, with replacement.
    picks = rng.integers(0, len(hosts), size=(N_RESAMPLES, len(hosts)))
    # 3. The mean over all the listings of the drawn hosts, so the mean is still per listing.
    means = (hosts["sum"].to_numpy()[picks].sum(axis=1)
             / hosts["count"].to_numpy()[picks].sum(axis=1))
    low, high = np.percentile(means, [2.5, 97.5])
    return {"mean": float(group["unavailable_share"].mean()), "low": float(low), "high": float(high),
            "listings": int(len(group))}


def plot_residuals(actual, predictions):
    """Residual against prediction for each model, side by side (Week 10: residual plots
    show structure that R² hides). Out-of-fold, so each point comes from a model that never saw it."""
    fig, axes = plt.subplots(1, len(predictions), figsize=(10, 4.2), sharex=True, sharey=True)
    for ax, (name, predicted) in zip(axes, predictions.items()):
        ax.scatter(predicted, actual - predicted, s=6, alpha=0.25)
        ax.axhline(0, color="black", linewidth=1)
        ax.set_title(f"{name} model")
        ax.set_xlabel("Predicted share of nights unavailable")
    axes[0].set_ylabel("Actual minus predicted share")
    fig.suptitle("Prediction errors, June 2026 (each listing predicted by a model that never saw its host)")
    fig.tight_layout()
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / "residuals.png", dpi=150)
    plt.close(fig)


def pct(result):
    return f"{result['mean']:.1%} (95% interval {result['low']:.1%} to {result['high']:.1%})"


def write_build_metrics(scores, overall, top, bottom, details):
    """Write results/metrics.json → "build", keeping the other blocks (test, failure) already there.

    details: more numbers about the finding that the report quotes (written into "finding").
    """
    path = RESULTS / "metrics.json"
    metrics = json.loads(path.read_text()) if path.exists() else {}

    def area(row):
        return {"neighbourhood": row["neighbourhood"], "mean": float(row["mean"]),
                "low": float(row["ci_low"]), "high": float(row["ci_high"]),
                "listings": int(row["listings"])}

    metrics["build"] = {
        "snapshot": paths.BUILD,
        "scores": {key: {k: float(v) for k, v in row.items() if k != "model"}
                   for key, row in scores.items()},
        "finding": {"overall": overall, "top": area(top), "bottom": area(bottom), **details},
    }
    path.write_text(json.dumps(metrics, indent=2) + "\n")


def main():
    table = prepare(pd.read_parquet(paths.derived() / "listings_model.parquet"))
    data = table[table["always_unavailable"] == 0].copy()

    models = {
        "guess the average (baseline)": Pipeline([("regression", DummyRegressor(strategy="mean"))]),
        "linear regression": build_model(with_price=True),
        "improved linear regression": build_model(with_price=True, improved=True),
        "linear regression without price (sensitivity check)": build_model(with_price=False),
        "improved linear regression without price (sensitivity check)": build_model(with_price=False, improved=True),
    }
    rows = [score(name, model, data, folds) for name, model in models.items()]
    # For comparison only: a random split that ignores hosts. If it scores better than the split
    # by host, the model is recognising hosts it has already seen rather than learning anything general.
    # It matters more for the improved model: host size is the same for all of a host's listings.
    random_split = KFold(n_splits=5, shuffle=True, random_state=SEED)
    rows.append(score("linear regression, random split ignoring hosts (comparison only)",
                      build_model(with_price=True), data, random_split))
    rows.append(score("improved linear regression, random split ignoring hosts (comparison only)",
                      build_model(with_price=True, improved=True), data, random_split))
    results = pd.DataFrame(rows)

    REPORTS.mkdir(exist_ok=True)
    results.round(4).to_csv(REPORTS / "model_scores.csv", index=False)
    print(f"Model scores, 5 folds split by host unless the name says otherwise ({len(data):,} listings):\n")
    print(results.round(3).to_string(index=False))

    # The locked model: fitted on every June listing in the model, read by src/evaluate.py.
    locked = build_model(with_price=True, improved=True)
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(locked.fit(data, data["unavailable_share"]), MODEL_FILE)

    # Out-of-fold predictions, one row per listing (read by the failure-modes analysis).
    predicted, fold = out_of_fold(locked, data)
    predictions = data[["listing_id", "host_id", "neighbourhood", "room_type", "accommodates",
                        "host_listings"]].assign(actual=data["unavailable_share"], predicted=predicted)
    predictions["residual"] = predictions["actual"] - predictions["predicted"]
    predictions["fold"] = fold
    RESULTS.mkdir(exist_ok=True)
    predictions.to_csv(RESULTS / "predictions.csv", index=False)
    baseline_predicted, _ = out_of_fold(build_model(with_price=True), data)
    plot_residuals(data["unavailable_share"], {"Baseline": baseline_predicted, "Improved": predicted})

    # The report quotes these: the three models, the improved one without price, and the
    # improved one on a random split (the comparison that shows how much host leakage adds).
    by_model = {"average": rows[0], "baseline": rows[1], "improved": rows[2],
                "improved_no_price": rows[4], "improved_random_split": rows[6]}

    rows = []
    for neighbourhood, group in data.groupby("neighbourhood"):
        result = bootstrap(group)
        rows.append({"neighbourhood": neighbourhood, "listings": len(group),
                     "hosts": group["host_id"].nunique(),
                     "largest_host_share": group["host_id"].value_counts().iloc[0] / len(group),
                     "mean": result["mean"], "ci_low": result["low"], "ci_high": result["high"]})
    by_area = pd.DataFrame(rows).sort_values("mean", ascending=False)
    by_area.round(4).to_csv(REPORTS / "neighbourhood_unavailability.csv", index=False)

    overall = bootstrap(data)
    with_blocked = bootstrap(table)
    big_enough = by_area[by_area["listings"] >= MIN_LISTINGS]
    top, bottom = big_enough.iloc[0], big_enough.iloc[-1]

    def area_pct(row):
        return pct({"mean": row["mean"], "low": row["ci_low"], "high": row["ci_high"]})

    finding = (
        f"Among the {len(data):,} Boston listings in the June 15, 2026 snapshot that have at least one "
        f"open night, the average listing is unavailable on {pct(overall)} of its calendar nights. "
        f"We compared all {len(big_enough)} neighbourhoods with at least {MIN_LISTINGS} listings and report "
        f"the two ends of the range: it is highest in {top['neighbourhood']}, {area_pct(top)}, "
        f"{top['listings']} listings; lowest in {bottom['neighbourhood']}, "
        f"{area_pct(bottom)}, {bottom['listings']} listings. "
        f"Because these two were picked out of {len(big_enough)}, the real gap is probably a little smaller. "
        f"The intervals resample hosts, not single listings, because one host's listings move together: "
        f"in {top['neighbourhood']} the largest host has {top['largest_host_share']:.0%} of the listings. "
        f"Including the {int(table['always_unavailable'].sum())} listings that are unavailable every night "
        f"raises the average to {pct(with_blocked)}. "
        f"Unavailable means booked or blocked by the host, so these numbers are an upper limit on real bookings. "
        # Week 9: name the population and the selection rule (p. 68), and what the interval leaves out (p. 44).
        f"Inside Airbnb only collects listings that are live on Airbnb on the scrape date, so the numbers describe "
        f"those listings, not every short-term rental in Boston. The intervals cover chance only: not which listings "
        f"were collected, and not whether a night was booked or blocked.\n"
    )
    (REPORTS / "finding.txt").write_text(finding)
    write_build_metrics(by_model, overall, top, bottom, {
        "neighbourhoods_compared": len(big_enough),
        "top_largest_host_share": float(top["largest_host_share"]),
        "always_unavailable": int(table["always_unavailable"].sum()),
        "with_always_unavailable": with_blocked,
    })

    print(f"\nUnavailable share by neighbourhood ({N_RESAMPLES:,} bootstrap resamples):\n")
    print(by_area.assign(**{c: by_area[c].map("{:.1%}".format)
                            for c in ["largest_host_share", "mean", "ci_low", "ci_high"]})
          .to_string(index=False))
    print("\n" + finding)
    print(f"Saved {MODEL_FILE.relative_to(paths.ROOT)} (improved model), results/metrics.json, "
          f"results/predictions.csv and reports/figures/residuals.png")


if __name__ == "__main__":
    main()
