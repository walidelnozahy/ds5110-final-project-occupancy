"""Clean one snapshot's tables (`make model`).

Run it with `python src/clean.py [--snapshot 2026-09-19]` (default: the June
build snapshot).

In:  data/derived/<snapshot>/audit.db   (built by src/load_db.py; refused rows are already out)
Out: data/derived/<snapshot>/clean.db   (the same tables, cleaned)

Fixes the problems in reports/audit.md that cleaning can fix:
  - sentinels: maximum_nights 1125 and 2147483647 mean "no limit", and a
    minimum_nights over 365 is not a real minimum. They become missing,
    and listings get a no_max_limit flag so the information isn't lost.
  - placeholder words (None, N/A...) become missing.
  - text: HTML tags and codes are removed, Unicode is put in NFC form, and
    spaces at the start and end are trimmed.

Everything is done on whole columns with pandas (no loops over rows).
At the end it reruns the checks in src/validate.py on the clean tables.
"""
import html
import sqlite3
import sys

import pandas as pd

import paths     # src/paths.py
import validate  # src/validate.py

SNAPSHOT = paths.snapshot_from_args("Clean one snapshot's audit.db into clean.db.")
AUDIT_DB = paths.derived(SNAPSHOT) / "audit.db"
CLEAN_DB = paths.derived(SNAPSHOT) / "clean.db"
if not AUDIT_DB.exists():
    sys.exit(f"{AUDIT_DB.relative_to(paths.ROOT)} not found. "
             f"Run python src/load_db.py --snapshot {SNAPSHOT} first.")

# Text columns that get the HTML and Unicode clean-up.
TEXT_COLUMNS = {
    "listings": ["name", "description", "property_type", "license"],
    "reviews": ["comments", "reviewer_name"],
    "hosts": ["host_name", "host_location"],
}


def blank_placeholders(df):
    """Placeholder words like 'None' or 'N/A' become missing, in every text column."""
    text = df.select_dtypes(include=["object", "string"]).columns
    marks = df[text].apply(lambda col: col.str.strip().str.lower().isin(validate.PLACEHOLDERS))
    df[text] = df[text].mask(marks)
    return df


def clean_text(col):
    """'Great&#39;s place<br />Near the T ' -> "Great's place Near the T"."""
    return (col.str.replace(validate.HTML_TAG, " ", regex=True)
               # html.unescape only knows lower-case names, and the data has '&Amp;'
               .str.replace(validate.HTML_ENTITY, lambda m: html.unescape(m.group(0).lower()), regex=True)
               .str.normalize("NFC")
               .str.replace(r"\s{2,}", " ", regex=True)
               .str.strip())


def fix_nights(df):
    """Sentinel nights become missing. Returns the no_max_limit flag (True = 'no limit')."""
    no_limit = df["maximum_nights"].isin([validate.NO_LIMIT_NIGHTS, validate.INT32_MAX])
    df["maximum_nights"] = df["maximum_nights"].mask(no_limit)
    df["minimum_nights"] = df["minimum_nights"].mask(df["minimum_nights"] > validate.MAX_MIN_NIGHTS)
    return no_limit


audit = sqlite3.connect(AUDIT_DB)
tables = {name: pd.read_sql(f"SELECT * FROM {name}", audit)
          for name in ("neighbourhoods", "hosts", "listings", "calendar", "reviews")}
before = {name: len(df) for name, df in tables.items()}

for name, columns in TEXT_COLUMNS.items():
    tables[name] = blank_placeholders(tables[name])
    for column in columns:
        tables[name][column] = clean_text(tables[name][column])

long_minimum = int((tables["listings"]["minimum_nights"] > validate.MAX_MIN_NIGHTS).sum())
tables["listings"]["no_max_limit"] = fix_nights(tables["listings"]).astype(int)
fix_nights(tables["calendar"])

# Cleaning changes values, never the number of rows.
for name, df in tables.items():
    assert len(df) == before[name], f"{name}: {before[name]:,} rows before cleaning, {len(df):,} after"

CLEAN_DB.unlink(missing_ok=True)  # derived: rebuild it every time
clean = sqlite3.connect(CLEAN_DB)
for name, df in tables.items():
    df.to_sql(name, clean, index=False)
clean.commit()

listings = tables["listings"]
print(f"{CLEAN_DB.relative_to(paths.ROOT)}: {len(listings):,} listings, {len(tables['calendar']):,} calendar rows, "
      f"{len(tables['reviews']):,} reviews (same as audit.db)")
print(f"  listings with maximum_nights 'no limit', now missing: {listings['no_max_limit'].sum():,}")
print(f"  listings with minimum_nights over {validate.MAX_MIN_NIGHTS}, now missing: {long_minimum:,}")

print("\nChecks on the clean data:")
errors = validate.validate(clean, skip=validate.NOT_FOR_CLEAN_DATA)
if errors:
    sys.exit(f"\nThe clean {SNAPSHOT} data still breaks a rule. Nothing is fixed silently: "
             "look at the rows, then decide in the open how to handle them.\n" + "\n".join(errors))
print("\nThe clean data passes every check that cleaning is meant to fix.")
