"""Validation checks on data/derived/<snapshot>/audit.db (`make audit`).

The schema already refuses bad rows one at a time. These checks cover rules
across rows and tables. Like the Week 8 validate(): collect every failure,
then stop and list them all. The script exits with status 1 if any check fails.

Run it with `python src/validate.py [path/to/audit.db]` (default: the June
build snapshot's audit.db).

The first 8 checks are the rules the June data keeps. The last 9 look for
problems the June data has: they run on `raw_listings` (listings.csv.gz as
text) where the typed `listings` table no longer shows the problem, and on
the typed tables where it does. Expect them to FAIL on the June data.
"""
import re
import sqlite3
import sys
from functools import lru_cache
from pathlib import Path

import paths  # src/paths.py

DB = paths.derived() / "audit.db"

# Signs of a wrong encoding (Week 5): UTF-8 read as Latin-1 ("CafÃ©"),
# or the replacement character left by a failed decode.
BROKEN_TEXT = ("Ã©", "Ã¨", "Ã¡", "Ã³", "Ã±", "Ã¼", "â€", "\ufffd")

# Leftover web markup. SQLite has no regular expressions of its own, so
# `validate` gives it the functions below.
HTML_TAG = r"(?i)</?(br|p|b|i|u|em|strong|ul|ol|li|a|div|span|h[1-6])\b[^>]*>"
HTML_ENTITY = r"(?i)&(amp|lt|gt|quot|apos|nbsp|#\d+|#x[0-9a-f]+);"

INT32_MAX = 2147483647   # what a program writes when it means "no limit"
NO_LIMIT_NIGHTS = 1125   # the value that stands in for "no limit" for most listings
MAX_MIN_NIGHTS = 365     # our choice: a minimum stay longer than a year is not a real minimum

# The columns of the `hosts` table. Listings repeat them once per listing.
HOST_COLUMNS = ("host_name", "host_since", "host_location", "host_profile_url",
                "host_is_superhost", "host_identity_verified", "host_total_listings_count")

PLACEHOLDERS = ("none", "null", "n/a", "na", "nan", "unknown", "undefined", "tbd", "-", "--")


def has_broken_text(column):
    return " OR ".join(f"instr({column}, '{s}') > 0" for s in BROKEN_TEXT)


def has_html(function, columns):
    return " OR ".join(f"{function}({c})" for c in columns)


@lru_cache(maxsize=None)
def compiled(pattern):
    return re.compile(pattern)


def placeholder_sql(con):
    """Every column of listings.csv.gz, so a placeholder word in a column the
    schema doesn't have (host_verifications, host_about) is found too."""
    columns = [row[1] for row in con.execute("PRAGMA table_info(raw_listings)")]
    marks = ", ".join(f"'{p}'" for p in PLACEHOLDERS)
    return " UNION ALL ".join(
        f'SELECT id FROM raw_listings WHERE LOWER(TRIM("{c}")) IN ({marks})' for c in columns)


# Each check: (the rule, a query that returns the ids of rows that break it).
# A query can also be a function that takes the connection and returns the query.
CHECKS = [
    ("calendar: no listing has more than 365 days",
     "SELECT listing_id FROM calendar GROUP BY listing_id HAVING COUNT(*) > 365"),
    # A listing's calendar starts on the day it was scraped and runs for a year. Listings
    # are scraped over a few days, so the snapshot's range runs from the first scrape to a
    # year after the last one (June: 2026-06-15 to 2027-07-05; September: 2026-09-19 to 2027-09-19).
    ("calendar: every date is real and between the first scrape and a year after the last scrape",
     "SELECT listing_id FROM calendar WHERE date(date) IS NOT date "
     "OR date NOT BETWEEN (SELECT MIN(last_scraped) FROM listings) "
     "AND (SELECT date(MAX(last_scraped), '+1 year', '-1 day') FROM listings)"),
    ("listings: every listing has calendar days",
     "SELECT listing_id FROM listings WHERE listing_id NOT IN (SELECT listing_id FROM calendar)"),
    ("listings: price is at most $10,000 a night",
     "SELECT listing_id FROM listings WHERE price > 10000"),
    ("listings: number_of_reviews matches the reviews table",
     "SELECT listing_id FROM listings LEFT JOIN "
     "(SELECT listing_id, COUNT(*) AS n FROM reviews GROUP BY listing_id) USING (listing_id) "
     "WHERE number_of_reviews <> COALESCE(n, 0)"),
    ("listings: a missing rating only happens when there are no reviews",
     "SELECT listing_id FROM listings WHERE review_scores_rating IS NULL AND number_of_reviews > 0"),
    ("reviews: no review is dated after its listing was scraped",
     "SELECT review_id FROM reviews r JOIN listings l USING (listing_id) WHERE r.date > l.last_scraped"),
    ("text: no broken characters in names, descriptions or reviews",
     f"SELECT listing_id FROM listings WHERE {has_broken_text('name')} OR {has_broken_text('description')} "
     f"UNION ALL SELECT review_id FROM reviews WHERE {has_broken_text('comments')} OR {has_broken_text('reviewer_name')}"),

    # From here on: problems the June data has (they fail on it, on purpose).
    ("listings: no listing repeats another's host, name, location, room type, size and bedrooms",
     "SELECT id FROM (SELECT id, COUNT(*) OVER (PARTITION BY host_id, name, latitude, longitude, "
     "room_type, accommodates, bedrooms) AS n FROM raw_listings) WHERE n > 1 ORDER BY CAST(id AS INTEGER)"),
    ("hosts: a host has the same details on every listing",
     "SELECT host_id FROM raw_listings GROUP BY host_id HAVING "
     + " OR ".join(f"COUNT(DISTINCT {c}) > 1" for c in HOST_COLUMNS)
     + " ORDER BY host_id"),
    ("text: no HTML tags (like <br />) in names, descriptions or reviews",
     f"SELECT listing_id FROM listings WHERE {has_html('has_html_tag', ('name', 'description'))} "
     f"UNION ALL SELECT review_id FROM reviews WHERE {has_html('has_html_tag', ('comments', 'reviewer_name'))} "
     f"UNION ALL SELECT host_id FROM hosts WHERE has_html_tag(host_name)"),
    ("text: no HTML entities (like &amp; or &#39;) in names, descriptions or reviews",
     f"SELECT listing_id FROM listings WHERE {has_html('has_html_entity', ('name', 'description'))} "
     f"UNION ALL SELECT review_id FROM reviews WHERE {has_html('has_html_entity', ('comments', 'reviewer_name'))} "
     f"UNION ALL SELECT host_id FROM hosts WHERE has_html_entity(host_name)"),
    (f"nights: maximum_nights is never {INT32_MAX}, the largest 32-bit integer",
     f"SELECT listing_id FROM listings WHERE maximum_nights = {INT32_MAX} "
     f"UNION ALL SELECT listing_id FROM calendar WHERE maximum_nights = {INT32_MAX}"),
    (f"nights: maximum_nights is never {NO_LIMIT_NIGHTS}, the largest stay Airbnb offers",
     f"SELECT listing_id FROM listings WHERE maximum_nights = {NO_LIMIT_NIGHTS} "
     f"UNION ALL SELECT listing_id FROM calendar WHERE maximum_nights = {NO_LIMIT_NIGHTS}"),
    (f"nights: minimum_nights is never over {MAX_MIN_NIGHTS}, a minimum stay longer than a year",
     f"SELECT listing_id FROM listings WHERE minimum_nights > {MAX_MIN_NIGHTS} "
     f"UNION ALL SELECT listing_id FROM calendar WHERE minimum_nights > {MAX_MIN_NIGHTS}"),
    ("listings.csv.gz: no value is a placeholder word (None, N/A) instead of empty",
     placeholder_sql),
    ("listings.csv.gz: every listing has a price",
     "SELECT id FROM raw_listings WHERE price = ''"),
]


# Checks that cleaning is not meant to fix (numbered from 1, as in reports/audit.md).
# src/clean.py skips them on the clean data, and prints why.
NOT_FOR_CLEAN_DATA = {
    9: "we can't tell look-alike listings from separate flats, so we keep them; "
       "the model splits by host, so one host's look-alikes are never on both sides of the split",
    10: "the load keeps one version of each host",
    16: "the placeholder words are only in columns we don't keep (host_verifications, host_about)",
    17: "a missing price is a real gap; the model fills it inside its pipeline",
}


def validate(con, skip=None):
    """Run every check, except those numbered in `skip`. Returns the failures
    (empty list = all passed)."""
    skip = skip or {}
    con.create_function("has_html_tag", 1, lambda v: v is not None and compiled(HTML_TAG).search(v) is not None,
                        deterministic=True)
    con.create_function("has_html_entity", 1, lambda v: v is not None and compiled(HTML_ENTITY).search(v) is not None,
                        deterministic=True)
    errors = []
    for number, (rule, sql) in enumerate(CHECKS, start=1):
        if number in skip:
            print(f"skip  {rule}: {skip[number]}")
            continue
        bad = con.execute(sql(con) if callable(sql) else sql).fetchall()
        print(("ok    " if not bad else "FAIL  ") + rule)
        if bad:
            errors.append(f"{rule}: {len(bad):,} rows break it (e.g. id {bad[0][0]})")
    return errors


if __name__ == "__main__":
    db = Path(sys.argv[1]) if len(sys.argv) > 1 else DB
    if not db.exists():
        sys.exit(f"{db} not found. Build it with `make audit`.")
    errors = validate(sqlite3.connect(db))
    if errors:
        sys.exit("\nValidation failed:\n" + "\n".join(errors))   # exit status 1
    print("\nAll validation checks passed.")
