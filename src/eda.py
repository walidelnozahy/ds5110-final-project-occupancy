"""Exploratory plots of the modelling table, before any summary (#19).

In:  data/derived/2026-06-15/listings_model.parquet   (src/features.py, #18)
Out: reports/eda/*.png                     one plot per file
     reports/eda/README.md                 every plot, with a one-sentence note under it

Run it with `python src/eda.py`. Both outputs are rebuilt every time, so don't edit them by hand.
Host names and listing URLs are never read, so they can't end up in a plot.

Season is part of the Occupancy question, but this step does not plot it: in one snapshot,
season and distance from the scrape date are mixed (reports/audit.md, limit 2). Seasonal
EDA waits for the final.
"""
import sys

import matplotlib
matplotlib.use("Agg")  # write files only, never open a window: works in a fresh environment
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

import paths  # noqa: E402  (src/paths.py)

ROOT = paths.ROOT
TABLE = paths.derived() / "listings_model.parquet"
OUT = ROOT / "reports" / "eda"

COLUMNS = ["listing_id", "unavailable_share", "always_unavailable", "price", "room_type",
           "neighbourhood", "minimum_nights", "number_of_reviews"]
PRICE_CAP = 1000   # the price plots stop here; the note says how many listings are above it
MIN_GROUP = 30     # neighbourhoods with fewer listings are marked, as in reports/finding.txt

if not TABLE.exists():
    sys.exit(f"{TABLE.relative_to(ROOT)} not found. Run python src/clean.py and python src/features.py first.")

df = pd.read_parquet(TABLE, columns=COLUMNS)
assert df["listing_id"].is_unique, "a listing appears twice"
assert df["unavailable_share"].between(0, 1).all(), "an unavailable share is outside 0 to 1"

OUT.mkdir(parents=True, exist_ok=True)
share = df["unavailable_share"]
# Same filter as src/model.py: closed calendars are not bookings (reports/audit.md, limit 1).
model_df = df[df["always_unavailable"] == 0]
plots = []  # (file name, title, note), in the order they appear in README.md


def save(fig, name, title, note):
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=100)
    plt.close(fig)
    plots.append((name, title, note))


def boxes(ax, groups, labels, horizontal=False):
    """One box per group of unavailable shares (Week 2: grouped box plot).

    Tick labels already carry n; each box also gets its median as a data label.
    showmeans=True adds the average (the finding uses means, not medians).
    """
    ax.boxplot(groups, tick_labels=labels, orientation="horizontal" if horizontal else "vertical",
               showmeans=True)
    for i, values in enumerate(groups, start=1):
        med = float(pd.Series(values).median())
        text = f"{med:.0%}"
        if horizontal:
            ax.text(med, i, f"  {text}", va="center", ha="left", fontsize=8)
        else:
            ax.text(i, med, text, va="bottom", ha="center", fontsize=8)
    if horizontal:
        ax.set_xlabel("Share of calendar nights unavailable")
    else:
        ax.set_ylabel("Share of calendar nights unavailable")


def label_bars(ax, horizontal=False):
    """Put the count on each bar: centered above a vertical bar, or to the right of a horizontal one."""
    for patch in ax.patches:
        value = patch.get_width() if horizontal else patch.get_height()
        text = f"{int(value):,}"
        if horizontal:
            ax.text(value, patch.get_y() + patch.get_height() / 2, f"  {text}",
                    va="center", ha="left", fontsize=8, color="black")
        else:
            ax.text(patch.get_x() + patch.get_width() / 2, value, text,
                    va="bottom", ha="center", fontsize=8, color="black")


def medians(frame, by):
    return frame.groupby(by, observed=True)["unavailable_share"].median()


# Distributions -----------------------------------------------------------------

fig, ax = plt.subplots(figsize=(8, 5))
ax.hist(share, bins=20, range=(0, 1))
ax.set_xlabel("Share of calendar nights unavailable")
ax.set_ylabel("Listings")
ax.set_title("Unavailable share per listing")
always, never = int(df["always_unavailable"].sum()), int((share == 0).sum())
save(fig, "01_unavailable_share.png", "Unavailable share",
     f"Listings spread across the whole range, with {always:,} unavailable every night and {never:,} "
     f"never unavailable, so the mean ({share.mean():.1%}) hides two piles at the ends.")

price = df["price"].dropna()
above = int((price > PRICE_CAP).sum())
fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.5))
left.hist(price, bins=50)
left.set_title("All prices")
right.hist(price[price <= PRICE_CAP], bins=40)
right.set_title(f"Prices up to ${PRICE_CAP:,}")
for ax in (left, right):
    ax.set_xlabel("Nightly price ($)")
    ax.set_ylabel("Listings")
save(fig, "02_price.png", "Price",
     f"Of the {len(price):,} listings with a price ({df['price'].isna().sum():,} have none), half charge under "
     f"${price.median():,.0f} a night, and {above:,} above ${PRICE_CAP:,} stretch the scale to the right.")

counts = df.groupby("room_type").size().sort_values(ascending=False)
fig, ax = plt.subplots(figsize=(8, 5))
ax.bar(counts.index, counts.values)
label_bars(ax)
ax.set_xlabel("Room type")
ax.set_ylabel("Listings")
ax.set_title("Listings by room type")
save(fig, "03_room_type.png", "Room type",
     f"{counts.index[0]} makes up {counts.iloc[0] / len(df):.0%} of listings, and "
     f"{counts.index[-1]} has only {counts.iloc[-1]:,}.")

hood = df.groupby("neighbourhood").size().sort_values()
fig, ax = plt.subplots(figsize=(8, 8))
ax.barh(hood.index, hood.values)
label_bars(ax, horizontal=True)
ax.set_xlabel("Listings")
ax.set_title("Listings by neighbourhood")
small = int((hood < MIN_GROUP).sum())
save(fig, "04_neighbourhood.png", "Neighbourhood",
     f"{hood.index[-1]} has the most listings ({hood.iloc[-1]:,}) and {small} of the {len(hood)} "
     f"neighbourhoods have fewer than {MIN_GROUP}, too few for a reliable average.")

nights = df["minimum_nights"].dropna()
top = [f"{int(n)} night{'' if n == 1 else 's'} ({c:,} listings)" for n, c in nights.value_counts().head(3).items()]
fig, ax = plt.subplots(figsize=(8, 5))
ax.hist(nights, bins=60)
ax.set_xlabel("Minimum nights")
ax.set_ylabel("Listings")
ax.set_title("Minimum stay")
save(fig, "05_minimum_nights.png", "Minimum nights",
     f"The most common minimum stays are {top[0]}, {top[1]} and {top[2]}, "
     f"with a long tail up to {int(nights.max())}.")

reviews = df["number_of_reviews"]
fig, ax = plt.subplots(figsize=(8, 5))
ax.hist(reviews, bins=50)
ax.set_xlabel("Number of reviews")
ax.set_ylabel("Listings")
ax.set_title("Reviews per listing")
save(fig, "06_number_of_reviews.png", "Number of reviews",
     f"{(reviews == 0).sum():,} listings have no reviews and the median is {reviews.median():.0f}, "
     f"but a few have over {reviews.quantile(0.99):,.0f}, so the distribution is very skewed.")

# Unavailable share against each variable (model set: always_unavailable == 0) ---

keep = model_df["price"].le(PRICE_CAP)
fig, ax = plt.subplots(figsize=(8, 5))
cells = ax.hexbin(model_df.loc[keep, "price"], model_df.loc[keep, "unavailable_share"],
                  gridsize=30, mincnt=1)
fig.colorbar(cells, ax=ax, label="Listings")
ax.set_xlabel("Nightly price ($)")
ax.set_ylabel("Share of calendar nights unavailable")
ax.set_title(f"Unavailable share against price (up to ${PRICE_CAP:,})")
by_price = medians(model_df, pd.cut(model_df["price"], bins=[0, 100, 200, 300, 500, PRICE_CAP]))
save(fig, "07_share_by_price.png", "Unavailable share against price",
     "The median unavailable share by price band is "
     + ", ".join(f"{m:.0%} at ${b.left:.0f}–{b.right:.0f}" for b, m in by_price.items())
     + f", with no clear trend; listings with no price ({model_df['price'].isna().sum():,}) are left out.")

room_counts = model_df.groupby("room_type").size().sort_values(ascending=False)
fig, ax = plt.subplots(figsize=(8, 5))
groups = {room: g["unavailable_share"] for room, g in model_df.groupby("room_type")}
order = room_counts.index
boxes(ax, [groups[r] for r in order],
      [f"{r}\n(n={len(groups[r]):,}){' *' if len(groups[r]) < MIN_GROUP else ''}" for r in order])
ax.set_title(f"Unavailable share by room type (* fewer than {MIN_GROUP} listings)")
by_room = medians(model_df, "room_type")
few = [r for r in order if len(groups[r]) < MIN_GROUP]
save(fig, "08_share_by_room_type.png", "Unavailable share by room type",
     "Median unavailable share: " + ", ".join(f"{r} {by_room[r]:.0%}" for r in order)
     + (f" ({', '.join(f'{r} has only {len(groups[r])} listings' for r in few)}, too few to compare)." if few else "."))

hood_stats = model_df.groupby("neighbourhood")["unavailable_share"].agg(["median", "mean", "size"])
by_hood = hood_stats["median"].sort_values()
groups = {h: g["unavailable_share"] for h, g in model_df.groupby("neighbourhood")}
fig, ax = plt.subplots(figsize=(8, 9))
boxes(ax, [groups[h] for h in by_hood.index],
      [f"{h} (n={int(hood_stats.loc[h, 'size'])}){' *' if hood_stats.loc[h, 'size'] < MIN_GROUP else ''}"
       for h in by_hood.index],
      horizontal=True)
ax.set_title(f"Unavailable share by neighbourhood (* fewer than {MIN_GROUP} listings)")
big = hood_stats[hood_stats["size"] >= MIN_GROUP]
med_top = big["median"].idxmax()
mean_top = big["mean"].idxmax()
chinatown = hood_stats.loc["Chinatown"]
save(fig, "09_share_by_neighbourhood.png", "Unavailable share by neighbourhood",
     f"By median, {med_top} is highest ({big.loc[med_top, 'median']:.0%}), but by average "
     f"{mean_top} is ({big.loc[mean_top, 'mean']:.1%}). Chinatown is mostly open "
     f"(median {chinatown['median']:.0%}), with a few heavily blocked listings raising the "
     f"average to {chinatown['mean']:.0%}.")

# 29 and 30 nights are two spikes of their own (05_minimum_nights.png), so they get one band.
night_bands = pd.cut(model_df["minimum_nights"], bins=[0, 1, 28, 30, 365],
                     labels=["1 night", "2–28 nights", "29–30 nights", "31+ nights"])
fig, ax = plt.subplots(figsize=(8, 5))
groups = {b: g["unavailable_share"] for b, g in model_df.groupby(night_bands, observed=True)}
boxes(ax, list(groups.values()), [f"{b}\n(n={len(g):,})" for b, g in groups.items()])
ax.set_xlabel("Minimum stay")
ax.set_title("Unavailable share by minimum stay")
by_nights = medians(model_df, night_bands)
save(fig, "10_share_by_minimum_nights.png", "Unavailable share by minimum nights",
     "Median unavailable share by minimum stay: "
     + ", ".join(f"{b} {m:.0%}" for b, m in by_nights.items())
     + f" ({model_df['minimum_nights'].isna().sum()} listing with no minimum is left out).")

model_reviews = model_df["number_of_reviews"]
review_bands = pd.cut(model_reviews, bins=[-1, 0, 9, 49, 99, model_reviews.max()],
                      labels=["0 reviews", "1–9", "10–49", "50–99", "100+"])
fig, ax = plt.subplots(figsize=(8, 5))
groups = {b: g["unavailable_share"] for b, g in model_df.groupby(review_bands, observed=True)}
boxes(ax, list(groups.values()), [f"{b}\n(n={len(g):,})" for b, g in groups.items()])
ax.set_xlabel("Number of reviews")
ax.set_title("Unavailable share by number of reviews")
by_reviews = medians(model_df, review_bands)
save(fig, "11_share_by_number_of_reviews.png", "Unavailable share by number of reviews",
     "Median unavailable share by number of reviews: "
     + ", ".join(f"{b} {m:.0%}" for b, m in by_reviews.items()) + ".")

# README.md: every plot with its note ---------------------------------------------

lines = ["# Exploratory plots", "",
         "Made by `python src/eda.py` from `data/derived/2026-06-15/listings_model.parquet`. "
         f"Plot 01 uses all {len(df):,} listings (including the {always:,} unavailable every "
         f"night); plots 07–11 use the same {len(model_df):,} listings as the model "
         "(`always_unavailable == 0`). These plots come before any summary of the finding. "
         "Don't edit this file by hand: rerun the script.", "",
         "The Occupancy question also asks about seasons. This step does not plot them: in one "
         "snapshot, season and distance from the scrape date are mixed (`reports/audit.md`, "
         "limit 2). Seasonal EDA waits for the final.", ""]
for name, title, note in plots:
    lines += [f"## {title}", "", f"![{title}]({name})", "", note, ""]
(OUT / "README.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
print(f"{OUT.relative_to(ROOT)}: {len(plots)} plots and README.md")
