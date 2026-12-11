"""Baseline model and preliminary finding (`make model`).

In:  data/derived/listings_model.parquet   (from src/features.py)
Out: reports/model_scores.csv               (cross-validated scores)
     reports/neighbourhood_unavailability.csv  (the finding: mean + 95% bootstrap interval)
     reports/finding.txt                    (the finding in one paragraph)

Outcome: each listing's unavailable share. The 341 listings that are unavailable
every night are left out: they look blocked by the host, not booked
(reports/audit.md, limit 1). The finding says how much they would change it.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold, KFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

SEED = 5110          # one fixed seed for every split and resample
N_RESAMPLES = 2000   # bootstrap resamples per neighbourhood
MIN_LISTINGS = 30    # smallest neighbourhood the headline compares (fewer gives a shaky interval)
ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"

table = pd.read_parquet(ROOT / "data" / "derived" / "listings_model.parquet")
data = table[table["always_unavailable"] == 0].copy()

# Fixed transformations, the same for every row, so they don't learn anything
# from the data and can sit outside the pipeline.
data["log_price"] = np.log(data["price"])
data["log_minimum_nights"] = np.log(data["minimum_nights"])
data["log_reviews"] = np.log1p(data["number_of_reviews"])
data["description_words"] = data["description"].fillna("").str.split().str.len()  # the text feature

# Missing values (reports/audit.md, "Missingness"):
#   price: missing because a listing with no open dates gets no quote, so the gap is
#     tied to the outcome. Median fill, and NO missing flag: the flag would hand the
#     model a symptom of the answer (Week 8: a flag is fair only if the same gaps
#     happen at prediction time for real-world reasons).
#   bedrooms, rating: gaps that new listings have too (bedrooms left blank, no reviews
#     yet), so median fill plus a missing flag.
#   minimum_nights: 1 listing whose minimum over 365 nights was set to missing.
# Every imputer learns its median from the training folds only, because it is inside the pipeline.
def build_model(with_price=True):
    parts = [
        ("gaps_flagged", SimpleImputer(strategy="median", add_indicator=True),
         ["bedrooms", "review_scores_rating"]),
        ("min_nights", SimpleImputer(strategy="median"), ["log_minimum_nights"]),
        ("as_is", "passthrough", ["accommodates", "no_max_limit", "log_reviews", "description_words"]),
        ("categories", OneHotEncoder(handle_unknown="ignore"), ["room_type", "neighbourhood"]),
    ]
    if with_price:
        parts.insert(0, ("price", SimpleImputer(strategy="median"), ["log_price"]))
    return Pipeline([("prepare", ColumnTransformer(parts)), ("regression", LinearRegression())])


# Split by host: one host's listings (e.g. dozens of near-identical company flats)
# are never in training and test at the same time.
folds = GroupKFold(n_splits=5, shuffle=True, random_state=SEED)


def score(name, model, cv):
    groups = data["host_id"] if isinstance(cv, GroupKFold) else None
    scores = cross_validate(model, data, data["unavailable_share"], groups=groups, cv=cv,
                            scoring={"r2": "r2", "mae": "neg_mean_absolute_error"})
    return {"model": name,
            "r2_mean": scores["test_r2"].mean(), "r2_sd": scores["test_r2"].std(),
            "mae_mean": -scores["test_mae"].mean(), "mae_sd": scores["test_mae"].std()}


models = {
    "guess the average (baseline)": Pipeline([("regression", DummyRegressor(strategy="mean"))]),
    "linear regression": build_model(with_price=True),
    "linear regression without price (sensitivity check)": build_model(with_price=False),
}
rows = []
for name, model in models.items():
    rows.append(score(name, model, folds))
# For comparison only: a random split that ignores hosts. If it scores better than the split
# by host, the model is recognising hosts it has already seen rather than learning anything general.
rows.append(score("linear regression, random split ignoring hosts (comparison only)",
                  build_model(with_price=True), KFold(n_splits=5, shuffle=True, random_state=SEED)))
results = pd.DataFrame(rows)

REPORTS.mkdir(exist_ok=True)
results.round(4).to_csv(REPORTS / "model_scores.csv", index=False)
print(f"Model scores, 5 folds split by host unless the name says otherwise ({len(data):,} listings):\n")
print(results.round(3).to_string(index=False))


# The finding: mean unavailable share per neighbourhood, with a 95% bootstrap interval.
rng = np.random.default_rng(SEED)


def bootstrap(group):
    """Mean and 95% percentile interval, resampling hosts with replacement.

    One host's listings move together (one company can own 40% of a neighbourhood),
    so they are drawn together, for the same reason the model splits by host.
    """
    # 1. One row per host: the sum of their listings' shares, and how many listings they have.
    hosts = group.groupby("host_id")["unavailable_share"].agg(["sum", "count"])
    # 2. Each resample draws as many hosts as there are, with replacement.
    picks = rng.integers(0, len(hosts), size=(N_RESAMPLES, len(hosts)))
    # 3. The mean over all the listings of the drawn hosts, so the mean is still per listing.
    means = (hosts["sum"].to_numpy()[picks].sum(axis=1)
             / hosts["count"].to_numpy()[picks].sum(axis=1))
    return group["unavailable_share"].mean(), *np.percentile(means, [2.5, 97.5])


rows = []
for neighbourhood, group in data.groupby("neighbourhood"):
    mean, low, high = bootstrap(group)
    rows.append({"neighbourhood": neighbourhood, "listings": len(group),
                 "hosts": group["host_id"].nunique(),
                 "largest_host_share": group["host_id"].value_counts().iloc[0] / len(group),
                 "mean": mean, "ci_low": low, "ci_high": high})
by_area = pd.DataFrame(rows).sort_values("mean", ascending=False)
by_area.round(4).to_csv(REPORTS / "neighbourhood_unavailability.csv", index=False)

overall = bootstrap(data)
with_blocked = bootstrap(table)
big_enough = by_area[by_area["listings"] >= MIN_LISTINGS]
top, bottom = big_enough.iloc[0], big_enough.iloc[-1]


def pct(mean, low, high):
    return f"{mean:.1%} (95% interval {low:.1%} to {high:.1%})"


finding = (
    f"Among the {len(data):,} Boston listings in the June 15, 2026 snapshot that have at least one "
    f"open night, the average listing is unavailable on {pct(*overall)} of its calendar nights. "
    f"Among neighbourhoods with at least {MIN_LISTINGS} listings, it is highest in {top['neighbourhood']}, {pct(top['mean'], top['ci_low'], top['ci_high'])}, "
    f"{top['listings']} listings; lowest in {bottom['neighbourhood']}, "
    f"{pct(bottom['mean'], bottom['ci_low'], bottom['ci_high'])}, {bottom['listings']} listings. "
    f"The intervals resample hosts, not single listings, because one host's listings move together: "
    f"in {top['neighbourhood']} the largest host has {top['largest_host_share']:.0%} of the listings. "
    f"Including the {int(table['always_unavailable'].sum())} listings that are unavailable every night "
    f"raises the average to {pct(*with_blocked)}. "
    f"Unavailable means booked or blocked by the host, so these numbers are an upper limit on real bookings.\n"
)
(REPORTS / "finding.txt").write_text(finding)

print(f"\nUnavailable share by neighbourhood ({N_RESAMPLES:,} bootstrap resamples):\n")
print(by_area.assign(**{c: by_area[c].map("{:.1%}".format)
                        for c in ["largest_host_share", "mean", "ci_low", "ci_high"]})
      .to_string(index=False))
print("\n" + finding)
