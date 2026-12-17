"""Count the quality problems in one snapshot's raw files.

Run it with `python src/quality.py [--snapshot 2026-09-19]` (default: the June
build snapshot). It is not part of `make audit`: it never fails, it only prints
counts. Every number in "Quality findings" in reports/audit.md comes from here
(the checks that pass or fail are in src/validate.py). Reads the raw files and
data/derived/<snapshot>/rejected.csv and audit.db (from src/load_db.py). Changes nothing.

Counts here are over the raw files, so they include rows the schema refused.
src/validate.py counts the rows that were loaded into audit.db, so a few of its
counts are smaller (for example HTML tags in reviews).

count_problems() also returns every count as {check: number}, so the June and
September snapshots can be compared check by check (results/data_changes.csv).
The check names never contain numbers, so they are the same in every snapshot.
"""
import gzip
import json
import sqlite3
import sys
import unicodedata

import pandas as pd

import paths  # src/paths.py


def count_problems(snapshot=paths.BUILD, verbose=True):
    """Count every quality problem in one snapshot. Returns {check: count}."""
    raw, derived = paths.raw(snapshot), paths.derived(snapshot)
    for needed in [derived / "rejected.csv", derived / "audit.db"]:
        if not needed.exists():
            sys.exit(f"{needed.relative_to(paths.ROOT)} not found. "
                     f"Run python src/load_db.py --snapshot {snapshot} first.")

    # keep_default_na=False: keep every cell as written, so a blank stays ''.
    listings = pd.read_csv(raw / "listings.csv.gz", dtype=str, keep_default_na=False)
    calendar = pd.read_csv(raw / "calendar.csv.gz", dtype=str, keep_default_na=False)
    reviews = pd.read_csv(raw / "reviews.csv.gz", dtype=str, keep_default_na=False)
    rejected = pd.read_csv(derived / "rejected.csv")
    with sqlite3.connect(derived / "audit.db") as con:
        loaded = set(pd.read_sql("SELECT listing_id FROM listings", con)["listing_id"].astype(str))

    counts = {}

    def show(count, what, detail=""):
        """Keep the count under `what`, and print it with `detail` (numbers that differ per snapshot)."""
        counts[what] = int(count)
        if verbose:
            print(f"{count:>9,}  {what}{detail}")

    def section(title):
        if verbose:
            print(f"\n== {title} ==")

    if verbose:
        print(f"Quality counts for the {snapshot} snapshot ({raw.relative_to(paths.ROOT).as_posix()})")

    section("Duplicates")
    for name, df in [("listings", listings), ("calendar", calendar), ("reviews", reviews)]:
        show(df.duplicated().sum(), f"exact duplicate rows in {name}")
    show(rejected["error"].str.contains("hosts.host_id").sum(), "hosts with the same id but different details")
    same = ["host_id", "name", "latitude", "longitude"]
    near = listings[listings.duplicated(same, keep=False)]
    show(len(near), "listings with the same host, name and coordinates",
         f" ({near.groupby(same).ngroups} groups, {near['host_id'].nunique()} hosts)")
    show(reviews.duplicated(["listing_id", "reviewer_id", "date"]).sum(),
         "reviews by the same person, same listing, same day")
    show(reviews.duplicated(["listing_id", "reviewer_id", "date", "comments"]).sum(),
         "reviews by the same person, same listing, same day, with the same text")

    # A stricter match than the one above: also the same room type, size and bedrooms.
    same_strict = same + ["room_type", "accommodates", "bedrooms"]
    strict = listings[listings.duplicated(same_strict, keep=False)]
    show(len(strict), "listings with the same host, name, location, room type, size and bedrooms",
         f" ({strict.groupby(same_strict).ngroups} groups)")

    # A host appears once per listing. Does it look the same on every listing?
    for column in ["host_name", "host_since", "host_location", "host_profile_url",
                   "host_is_superhost", "host_identity_verified", "host_total_listings_count"]:
        show((listings.groupby("host_id")[column].nunique() > 1).sum(),
             f"hosts with a different {column} on different listings")

    # The load refuses a calendar row or review whose listing is not in audit.db, with the
    # same error ("FOREIGN KEY constraint failed") for two different reasons:
    #   - the listing is not in the listings file at all (June: 36 listings), or
    #   - the listing is in the file, but the schema refused it (September: 39 listings
    #     with a blank minimum_nights), so its calendar rows and reviews went with it.
    # Counting them apart keeps the second from looking like a gap in the raw files.
    section("Rows refused by the load")
    in_file = set(listings["id"])
    refused = in_file - loaded
    show(rejected["table"].eq("listings").sum(), "listings refused by the schema")
    show(listings.loc[listings["id"].isin(refused), "minimum_nights"].eq("").sum(),
         "of those, listings with a blank minimum_nights")
    no_listing = ~calendar["listing_id"].isin(in_file)
    show(no_listing.sum(), "calendar rows for listings not in the listings file")
    show(calendar.loc[no_listing, "listing_id"].nunique(), "listings behind those rows")
    show(calendar["listing_id"].isin(refused).sum(), "calendar rows of listings the schema refused")
    show((~reviews["listing_id"].isin(in_file)).sum(), "reviews for listings not in the listings file")
    show(reviews["listing_id"].isin(refused).sum(), "reviews of listings the schema refused")
    show(rejected["error"].str.contains("maximum_nights >= minimum_nights").sum(),
         "calendar rows with max nights below min nights")

    section("Encodings")
    files = ["listings.csv.gz", "calendar.csv.gz", "reviews.csv.gz"]
    show(sum(gzip.open(raw / f).read(3) == b"\xef\xbb\xbf" for f in files), "files starting with a byte-order mark (BOM)")
    text = {"listings.name": listings["name"], "listings.description": listings["description"],
            "reviews.comments": reviews["comments"], "reviews.reviewer_name": reviews["reviewer_name"]}
    for column, values in text.items():
        show(values.str.contains(r"Ã[\x80-\xbf]|â€|Â[\x80-\xbf]").sum(), f"{column}: broken characters like 'Ã©'")
        show(values.str.contains("\ufffd", regex=False).sum(), f"{column}: replacement character")
        show(values.str.contains(r"<br\s*/?>|</?b>").sum(), f"{column}: HTML tags like <br />")
        show(values.str.contains(r"&#?\w+;").sum(), f"{column}: HTML codes like &#39;")
        show((values != values.map(lambda s: unicodedata.normalize("NFC", s))).sum(), f"{column}: not in NFC form")
        show((values != values.str.strip()).sum(), f"{column}: spaces at the start or end")

    section("Sentinels (placeholder values)")
    for name, df in [("listings", listings), ("calendar rows", calendar)]:
        # A blank becomes missing (NaN), which is never equal to or above a sentinel.
        max_nights = pd.to_numeric(df["maximum_nights"])
        show((max_nights == 1125).sum(), f"{name} with maximum_nights = 1125 (Airbnb's 'no limit')")
        show((max_nights == 2147483647).sum(), f"{name} with maximum_nights = 2147483647 (largest 32-bit number)")
        show((pd.to_numeric(df["minimum_nights"]) > 365).sum(),
             f"{name} with minimum_nights over 365 (a stay longer than a year)")
        show(df["minimum_nights"].eq("").sum(), f"{name} with a blank minimum_nights")
    words = {"none", "null", "n/a", "na", "nan", "unknown", "undefined", "tbd", "-", "--"}
    for column in listings.columns:
        count = listings[column].str.strip().str.lower().isin(words).sum()
        if count:
            show(count, f"listings.{column}: placeholder word like 'None' or 'N/A' instead of empty")
    blank = [c for c in listings.columns if listings[c].eq("").all()]
    show(len(blank), "listings columns blank in every row", ": " + ", ".join(blank))
    show(listings["license"].str.startswith("Exempt").sum(), "licenses that say 'Exempt: ...'")
    no_rating = listings["review_scores_rating"].eq("")
    show(no_rating.sum(), "listings with no rating")
    show((no_rating & listings["number_of_reviews"].eq("0")).sum(), "of those, listings with no reviews yet")

    section("Price parsing")
    price = listings["price"]
    show(price.eq("").sum(), "listings with no price")
    show(price.str.contains(",", regex=False).sum(), "prices with a comma, like '$1,200.00'")
    show((price.ne("") & ~price.str.match(r"^\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")).sum(),
         "prices that are not in the form '$1,200.00'")
    number = pd.to_numeric(price.str.replace("$", "").str.replace(",", ""))
    show((number <= 0).sum(), "prices of 0 or less")
    show((number < 20).sum(), "prices under $20")
    show((number > 1000).sum(), "prices over $1,000")
    quotes = listings.loc[listings["price_quote_raw"] != "", "price_quote_raw"].map(lambda s: json.loads(s)["quote"])
    show(len(quotes), "listings whose price comes from a quote for set dates")
    show(quotes.map(lambda q: any("monthly" in (i["description"] or "").lower()
                                  for i in q["raw_price_line_items"] or [])).sum(), "quotes that are a monthly average")
    show(quotes.map(lambda q: q["discount_amount"] is not None).sum(), "quotes with a discount")
    show(quotes.map(lambda q: q["is_available"] is False).sum(), "quotes that came back 'unavailable'")
    show(quotes.map(lambda q: len(str(q["price_per_night"]).partition(".")[2]) > 2).sum(),
         "quotes with more than 2 decimals, like 146.2068965517241379310344828")

    return counts


if __name__ == "__main__":
    count_problems(paths.snapshot_from_args("Count the quality problems in one snapshot's raw files."))
