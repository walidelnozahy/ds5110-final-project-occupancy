"""Build data/derived/audit.db from the June 15 raw files (`make audit`).

Same idea as the Week 6 registrar load.py: the schema decides which rows are
bad. Every refused row is saved with SQLite's error message to
data/derived/rejected.csv. `raw_listings` keeps listings.csv.gz as text, so
the quality checks (src/validate.py) can see what the typed `listings` table no
longer shows. The raw files are never edited.
"""
import csv
import gzip
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "2026-06-15"
DB = ROOT / "data" / "derived" / "audit.db"
REJECTED = ROOT / "data" / "derived" / "rejected.csv"
TABLES = ("neighbourhoods", "hosts", "listings", "calendar", "reviews")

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
print(f"Rejected rows and why: {REJECTED.relative_to(ROOT)}")
