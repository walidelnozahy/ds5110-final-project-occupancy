"""Check that src/validate.py really fails when a rule is broken (`make audit`).

Part 1 uses a copy of audit.db in memory, so the real database never changes.
It breaks five of the first eight rules on purpose.

Part 2 uses a tiny database with the same tables as audit.db, so it doesn't
need the raw files. For each of the nine rules that look for problems in the
June data it checks that:
  - clean data passes every rule,
  - breaking the data in one way fails that rule and no other,
  - the script exits with status 1 on bad data and 0 on good data.
"""
import contextlib
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from validate import DB, validate  # noqa: E402

# ---------------------------------------------------------------- Part 1 ----
con = sqlite3.connect(":memory:")
sqlite3.connect(DB).backup(con)

# Break five rules on purpose.
listing = con.execute("SELECT listing_id FROM listings LIMIT 1").fetchone()[0]
con.execute("INSERT INTO calendar VALUES (?, '2030-01-01', 't', 1, 30)", (listing,))  # 366 days, and a date out of range
con.execute("UPDATE listings SET price = 50000 WHERE listing_id = ?", (listing,))
con.execute("UPDATE listings SET number_of_reviews = number_of_reviews + 1 WHERE listing_id = ?", (listing,))
con.execute("UPDATE reviews SET comments = 'CafÃ© ZoÃ«' WHERE review_id = (SELECT MIN(review_id) FROM reviews)")  # Week 5 mojibake

print("Running the checks on a copy with five rules broken on purpose:\n")
errors = "\n".join(validate(con))
expected = ["more than 365 days", "every date is real", "at most $10,000",
            "number_of_reviews matches", "no broken characters"]
missed = [rule for rule in expected if rule not in errors]
if missed:
    sys.exit(f"\nFAIL: these checks did not catch the broken data: {missed}")
print(f"\nok    all {len(expected)} broken rules were caught.")

# ---------------------------------------------------------------- Part 2 ----
print("\nRunning the checks on a tiny database:\n")
failures = []


def check(ok, message):
    print(("ok    " if ok else "FAIL  ") + message)
    if not ok:
        failures.append(message)


# One good row for each column of raw_listings that a check reads, plus the
# other columns the checks scan for placeholder words. Nothing is empty.
GOOD_RAW = {
    "id": "1", "host_id": "10", "name": "Sunny room", "latitude": "42.35", "longitude": "-71.06",
    "room_type": "Private room", "accommodates": "2", "bedrooms": "1",
    "picture_url": "https://example.com/1.jpg", "host_name": "Ana", "host_since": "2020-01-01",
    "host_location": "Boston", "host_profile_url": "https://example.com/u/10",
    "host_is_superhost": "f", "host_identity_verified": "t", "host_total_listings_count": "1",
    "host_verifications": "['email']", "price": "$100.00", "price_quote_price_per_night": "100.00",
    "minimum_nights": "1", "estimated_occupancy_l365d": "120",
}
OTHER_PICTURE = "https://example.com/2.jpg"   # a second raw row must not be an exact copy of the first


def insert(con, table, row):
    names = ", ".join(row)
    con.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(row))})", list(row.values()))


def add_raw(con, **changes):
    insert(con, "raw_listings", {**GOOD_RAW, **changes})


def clean_db(path=":memory:"):
    con = sqlite3.connect(path)
    con.executescript((ROOT / "sql" / "schema.sql").read_text())
    con.execute("CREATE TABLE raw_listings (" + ", ".join(f"{c} TEXT" for c in GOOD_RAW) + ") STRICT")
    add_raw(con)
    con.execute("INSERT INTO neighbourhoods VALUES ('Back Bay')")
    con.execute("INSERT INTO hosts (host_id, host_name) VALUES (10, 'Ana')")
    insert(con, "listings", {
        "listing_id": 1, "host_id": 10, "neighbourhood": "Back Bay", "name": "Sunny room",
        "description": "A sunny room.", "latitude": 42.35, "longitude": -71.06,
        "property_type": "Private room in rental unit", "room_type": "Private room",
        "accommodates": 2, "bedrooms": 1, "price": 100.0, "minimum_nights": 1, "maximum_nights": 30,
        "has_availability": "t", "availability_365": 100, "number_of_reviews": 1,
        "review_scores_rating": 4.5, "license": None, "last_scraped": "2026-06-16"})
    insert(con, "calendar", {"listing_id": 1, "date": "2026-06-16", "available": "t",
                             "minimum_nights": 1, "maximum_nights": 30})
    insert(con, "reviews", {"review_id": 1, "listing_id": 1, "date": "2026-06-10", "reviewer_id": 7,
                            "reviewer_name": "Bo", "comments": "Great stay."})
    con.commit()
    return con


def set_text(table, column, value):
    return lambda con: con.execute(f"UPDATE {table} SET {column} = ?", (value,))


# For every rule: a piece of its text (to find it in the failure list) and how
# to break the clean data so that this rule, and no other, fails.
BAD = {
    "repeats another's host": lambda con: add_raw(con, id="2", picture_url=OTHER_PICTURE),
    "same details on every listing": lambda con: add_raw(
        con, id="2", name="Other", latitude="42.36", picture_url=OTHER_PICTURE, host_profile_url=""),
    "no HTML tags": set_text("reviews", "comments", "Nice place.<br />Quiet."),
    "no HTML entities": set_text("reviews", "reviewer_name", "O&#39;Neal"),
    "is never 2147483647": set_text("listings", "maximum_nights", 2147483647),
    "is never 1125": set_text("calendar", "maximum_nights", 1125),
    "is never over 365": lambda con: con.execute(
        "UPDATE listings SET minimum_nights = 999, maximum_nights = 2000"),
    "placeholder word": set_text("raw_listings", "host_verifications", "None"),
    "has a price": set_text("raw_listings", "price", ""),
}


def run(con):
    """validate() prints a line for every rule: keep that out of this report."""
    with contextlib.redirect_stdout(io.StringIO()):
        return validate(con)


# Each rule is named by a piece of its text, and that piece must find exactly one rule.
from validate import CHECKS  # noqa: E402
for piece in BAD:
    found = [rule for rule, _ in CHECKS if piece in rule]
    check(len(found) == 1, f"the piece '{piece}' names exactly one rule ({len(found)} found)")

# 1. Clean data passes every rule, the first eight too.
errors = run(clean_db())
check(errors == [], f"clean data: all {len(CHECKS)} rules find nothing" + (f" (failed: {errors})" if errors else ""))

# 2. Bad data fails the rule it was made for, and only that rule.
for piece, make_bad in BAD.items():
    con = clean_db()
    make_bad(con)
    errors = run(con)
    check(len(errors) == 1 and piece in errors[0] and "rows break it (e.g. id " in errors[0],
          f"bad data: '{piece}' fails with a count and an example, and nothing else fails"
          + ("" if len(errors) == 1 else f" ({len(errors)} failed)"))

# 3. The script itself stops on bad data and not on good data.
# validate.py prints characters like é, and a Windows console or pipe may use cp1252.
# Force UTF-8 on the child so we can decode what it wrote.
env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
with tempfile.TemporaryDirectory() as folder:
    runs = {}
    for label, piece in (("clean", None), ("bad", "has a price")):
        path = Path(folder) / f"{label}.db"
        con = clean_db(path)
        if piece:
            BAD[piece](con)
        con.commit()
        con.close()
        runs[label] = subprocess.run([sys.executable, str(ROOT / "src" / "validate.py"), str(path)],
                                     capture_output=True, text=True, encoding="utf-8",
                                     errors="replace", env=env)
check(runs["clean"].returncode == 0, "validate.py exits with status 0 on good data")
check(runs["bad"].returncode == 1, "validate.py exits with status 1 on bad data")
check("FAIL  listings.csv.gz: every listing has a price" in runs["bad"].stdout,
      "validate.py prints the failing rule")

if failures:
    sys.exit(f"\n{len(failures)} validation test(s) failed.")
print("\nAll validation tests passed.")
