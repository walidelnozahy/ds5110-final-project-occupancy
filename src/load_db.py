"""Build data/derived/<snapshot>/audit.db from one snapshot's raw files (`make audit`).

Run it with `python src/load_db.py [--snapshot 2026-09-19]` (default: the June
build snapshot).

Same idea as the Week 6 registrar load.py: the schema decides which rows are
bad. Every refused row is saved with SQLite's error message to
data/derived/<snapshot>/rejected.csv. `raw_listings` keeps listings.csv.gz as
text, so the quality checks (src/validate.py) can see what the typed `listings`
table no longer shows. The raw files are never edited.
"""
import csv
import gzip
import json
import sqlite3
import sys

import paths  # src/paths.py

ROOT = paths.ROOT
SNAPSHOT = paths.snapshot_from_args("Load one snapshot's raw files into audit.db.")
RAW = paths.raw(SNAPSHOT)
DB = paths.derived(SNAPSHOT) / "audit.db"
REJECTED = paths.derived(SNAPSHOT) / "rejected.csv"
TABLES = ("neighbourhoods", "hosts", "listings", "calendar", "reviews")

# The raw columns this script reads. A snapshot without one of them stops here,
# with the names, instead of failing halfway through the load.
NEEDED = {
    "listings.csv.gz": ["id", "host_id", "host_name", "host_since", "host_location", "host_profile_url",
                        "host_is_superhost", "host_identity_verified", "host_total_listings_count",
                        "neighbourhood_cleansed", "name", "description", "latitude", "longitude",
                        "property_type", "room_type", "accommodates", "bedrooms", "price",
                        "minimum_nights", "maximum_nights", "has_availability", "availability_365",
                        "number_of_reviews", "review_scores_rating", "license", "last_scraped"],
    "calendar.csv.gz": ["listing_id", "date", "available", "minimum_nights", "maximum_nights"],
    "reviews.csv.gz": ["id", "listing_id", "date", "reviewer_id", "reviewer_name", "comments"],
}

# STRICT tables need SQLite 3.37 or newer.
if sqlite3.sqlite_version_info < (3, 37, 0):
    sys.exit(f"Your Python uses SQLite {sqlite3.sqlite_version}; STRICT tables need 3.37+.")


def blank_to_none(value):
    """A blank CSV cell arrives as '' (an empty string), not as NULL."""
    return None if value == "" else value


def to_number(value, kind):
    """Convert text to a number when it is one. Otherwise leave it as text,
    so that the schema, not this script, decides whether to refuse it."""
    value = blank_to_none(value)
    if value is None:
        return None
    try:
        return kind(value)
    except ValueError:
        return value


def to_price(value):
    """'$1,200.00' -> 1200.0. Anything else stays text, and the schema refuses it."""
    return to_number(value.replace("$", "").replace(",", ""), float)


def read(name):
    with gzip.open(RAW / name, "rt", newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


for name, needed in NEEDED.items():
    with gzip.open(RAW / name, "rt", newline="", encoding="utf-8") as f:
        header = next(csv.reader(f))
    missing = [c for c in needed if c not in header]
    if missing:
        sys.exit(f"{(RAW / name).relative_to(ROOT)} has no column {', '.join(missing)}. "
                 "The load needs it, so it stops here.")

DB.parent.mkdir(parents=True, exist_ok=True)
DB.unlink(missing_ok=True)                      # the database is derived: rebuild it
con = sqlite3.connect(DB)
con.executescript((ROOT / "sql" / "schema.sql").read_text())
con.execute("PRAGMA foreign_keys = ON")         # applies to this connection only

rejected = []


def insert(table, values):
    placeholders = ", ".join("?" * len(values))
    try:
        con.execute(f"INSERT INTO {table} VALUES ({placeholders})", values)
    except sqlite3.Error as err:
        rejected.append((table, values, str(err)))


# Parents before children, so foreign keys have something to point to.
geojson = json.loads((RAW / "neighbourhoods.geojson").read_text(encoding="utf-8"))
for feature in geojson["features"]:
    insert("neighbourhoods", (feature["properties"]["neighbourhood"],))

# A host with several listings appears once per listing. Insert each version of
# a host once: a second, different version of the same host_id is refused.
listings = list(read("listings.csv.gz"))

# listings.csv.gz exactly as Inside Airbnb wrote it: every column, all text, no
# constraints. `listings` keeps typed columns only, so the price as text and the
# price_quote_* columns would be lost.
columns = list(listings[0])
con.execute("CREATE TABLE raw_listings (" + ", ".join(f'"{c}" TEXT' for c in columns) + ") STRICT")
con.executemany(f"INSERT INTO raw_listings VALUES ({', '.join('?' * len(columns))})",
                [list(r.values()) for r in listings])

seen_hosts = set()
for r in listings:
    host = (to_number(r["host_id"], int), blank_to_none(r["host_name"]),
            blank_to_none(r["host_since"]), blank_to_none(r["host_location"]),
            blank_to_none(r["host_profile_url"]), blank_to_none(r["host_is_superhost"]),
            blank_to_none(r["host_identity_verified"]),
            to_number(r["host_total_listings_count"], int))
    if host not in seen_hosts:
        seen_hosts.add(host)
        insert("hosts", host)

for r in listings:
    insert("listings", (
        to_number(r["id"], int), to_number(r["host_id"], int), r["neighbourhood_cleansed"],
        blank_to_none(r["name"]), blank_to_none(r["description"]),
        to_number(r["latitude"], float), to_number(r["longitude"], float),
        blank_to_none(r["property_type"]), r["room_type"],
        to_number(r["accommodates"], int), to_number(r["bedrooms"], int), to_price(r["price"]),
        to_number(r["minimum_nights"], int), to_number(r["maximum_nights"], int),
        blank_to_none(r["has_availability"]), to_number(r["availability_365"], int),
        to_number(r["number_of_reviews"], int), to_number(r["review_scores_rating"], float),
        blank_to_none(r["license"]), r["last_scraped"]))

for r in read("calendar.csv.gz"):
    insert("calendar", (to_number(r["listing_id"], int), r["date"], r["available"],
                        to_number(r["minimum_nights"], int), to_number(r["maximum_nights"], int)))

for r in read("reviews.csv.gz"):
    insert("reviews", (to_number(r["id"], int), to_number(r["listing_id"], int), r["date"],
                       to_number(r["reviewer_id"], int), blank_to_none(r["reviewer_name"]),
                       blank_to_none(r["comments"])))

con.commit()

with open(REJECTED, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["table", "row", "error"])
    writer.writerows(rejected)

for table in TABLES:
    loaded = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    refused = sum(1 for t, _, _ in rejected if t == table)
    print(f"{table:15s} {loaded:>9,} loaded  {refused:>6,} rejected")
print(f"{'raw_listings':15s} {len(listings):>9,} copied as text")
print(f"Snapshot {SNAPSHOT}: {DB.relative_to(ROOT)}")
print(f"Rejected rows and why: {REJECTED.relative_to(ROOT)}")
