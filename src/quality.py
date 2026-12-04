"""Count the quality problems in the June 15 raw files.

Run it with `python src/quality.py`. It is not part of `make audit`: it never
fails, it only prints counts. Every number in "Quality findings" in
reports/audit.md comes from here (the checks that pass or fail are in
src/validate.py). Reads the raw files and data/derived/rejected.csv. Changes nothing.

Counts here are over the raw files, so they include rows the schema refused.
src/validate.py counts the rows that were loaded into audit.db, so a few of its
counts are smaller (for example HTML tags in reviews).
"""
import gzip
import json
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "2026-06-15"

# keep_default_na=False: keep every cell as written, so a blank stays ''.
listings = pd.read_csv(RAW / "listings.csv.gz", dtype=str, keep_default_na=False)
calendar = pd.read_csv(RAW / "calendar.csv.gz", dtype=str, keep_default_na=False)
reviews = pd.read_csv(RAW / "reviews.csv.gz", dtype=str, keep_default_na=False)
rejected = pd.read_csv(ROOT / "data" / "derived" / "rejected.csv")


def show(count, what):
    print(f"{count:>9,}  {what}")


print("\n== Duplicates ==")
for name, df in [("listings", listings), ("calendar", calendar), ("reviews", reviews)]:
    show(df.duplicated().sum(), f"exact duplicate rows in {name}")
show(rejected["error"].str.contains("hosts.host_id").sum(), "hosts with the same id but different details")
same = ["host_id", "name", "latitude", "longitude"]
near = listings[listings.duplicated(same, keep=False)]
show(len(near), f"listings with the same host, name and coordinates "
                f"({near.groupby(same).ngroups} groups, {near['host_id'].nunique()} hosts)")
show(reviews.duplicated(["listing_id", "reviewer_id", "date"]).sum(), "reviews by the same person, same listing, same day")
show(reviews.duplicated(["listing_id", "reviewer_id", "date", "comments"]).sum(),
     "reviews by the same person, same listing, same day, with the same text")

# A stricter match than the one above: also the same room type, size and bedrooms.
same_strict = same + ["room_type", "accommodates", "bedrooms"]
strict = listings[listings.duplicated(same_strict, keep=False)]
show(len(strict), f"listings with the same host, name, location, room type, size and bedrooms "
                  f"({strict.groupby(same_strict).ngroups} groups)")

# A host appears once per listing. Does it look the same on every listing?
for column in ["host_name", "host_since", "host_location", "host_profile_url",
               "host_is_superhost", "host_identity_verified", "host_total_listings_count"]:
    show((listings.groupby("host_id")[column].nunique() > 1).sum(),
         f"hosts with a different {column} on different listings")

print("\n== Rows with no matching listing (refused by the load) ==")
no_listing = rejected["error"].eq("FOREIGN KEY constraint failed")
show((no_listing & rejected["table"].eq("calendar")).sum(), "calendar rows")
show(calendar.loc[~calendar["listing_id"].isin(listings["id"]), "listing_id"].nunique(), "listings behind those rows")
show((no_listing & rejected["table"].eq("reviews")).sum(), "reviews")
show(rejected["error"].str.contains("maximum_nights >= minimum_nights").sum(), "calendar rows with max nights below min nights")

print("\n== Encodings ==")
files = ["listings.csv.gz", "calendar.csv.gz", "reviews.csv.gz"]
show(sum(gzip.open(RAW / f).read(3) == b"\xef\xbb\xbf" for f in files), "files starting with a byte-order mark (BOM)")
text = {"listings.name": listings["name"], "listings.description": listings["description"],
        "reviews.comments": reviews["comments"], "reviews.reviewer_name": reviews["reviewer_name"]}
for column, values in text.items():
    show(values.str.contains(r"Ã[\x80-\xbf]|â€|Â[\x80-\xbf]").sum(), f"{column}: broken characters like 'Ã©'")
    show(values.str.contains("\ufffd", regex=False).sum(), f"{column}: replacement character")
    show(values.str.contains(r"<br\s*/?>|</?b>").sum(), f"{column}: HTML tags like <br />")
    show(values.str.contains(r"&#?\w+;").sum(), f"{column}: HTML codes like &#39;")
    show((values != values.map(lambda s: unicodedata.normalize("NFC", s))).sum(), f"{column}: not in NFC form")
    show((values != values.str.strip()).sum(), f"{column}: spaces at the start or end")

print("\n== Sentinels (placeholder values) ==")
for name, df in [("listings", listings), ("calendar rows", calendar)]:
    max_nights = pd.to_numeric(df["maximum_nights"])
    show((max_nights == 1125).sum(), f"{name} with maximum_nights = 1125 (Airbnb's 'no limit')")
    show((max_nights == 2147483647).sum(), f"{name} with maximum_nights = 2147483647 (largest 32-bit number)")
    show((pd.to_numeric(df["minimum_nights"]) > 365).sum(), f"{name} with minimum_nights over 365 (a stay longer than a year)")
words = {"none", "null", "n/a", "na", "nan", "unknown", "undefined", "tbd", "-", "--"}
for column in listings.columns:
    count = listings[column].str.strip().str.lower().isin(words).sum()
    if count:
        show(count, f"listings.{column}: placeholder word like 'None' or 'N/A' instead of empty")
blank = [c for c in listings.columns if listings[c].eq("").all()]
show(len(blank), "listings columns blank in every row: " + ", ".join(blank))
show(listings["license"].str.startswith("Exempt").sum(), "licenses that say 'Exempt: ...'")
no_rating = listings["review_scores_rating"].eq("")
show(no_rating.sum(), "listings with no rating")
show((no_rating & listings["number_of_reviews"].eq("0")).sum(), "of those, listings with no reviews yet")

print("\n== Price parsing ==")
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
