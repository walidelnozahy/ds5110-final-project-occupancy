"""Build the modelling table: one row per listing (`make model`).

Run it with `python src/features.py [--snapshot 2026-09-19]` (default: the June
build snapshot).

In:  data/derived/<snapshot>/clean.db                (from src/clean.py)
     sql/occupancy.sql                               (our measure, per listing)
     sql/listing_facts.sql                           (licence, superhost, reviews per month)
Out: data/derived/<snapshot>/listings_model.parquet
"""
import sqlite3
import sys

import pandas as pd

import paths  # src/paths.py

ROOT = paths.ROOT
SNAPSHOT = paths.snapshot_from_args("Build one snapshot's modelling table from clean.db.")
CLEAN_DB = paths.derived(SNAPSHOT) / "clean.db"
OUT = paths.derived(SNAPSHOT) / "listings_model.parquet"
if not CLEAN_DB.exists():
    sys.exit(f"{CLEAN_DB.relative_to(ROOT)} not found. Run python src/clean.py --snapshot {SNAPSHOT} first.")

LISTING_COLUMNS = ["listing_id", "host_id", "neighbourhood", "room_type", "accommodates", "bedrooms",
                   "price", "minimum_nights", "maximum_nights", "no_max_limit", "number_of_reviews",
                   "review_scores_rating", "description"]

con = sqlite3.connect(CLEAN_DB)
listings = pd.read_sql(f"SELECT {', '.join(LISTING_COLUMNS)} FROM listings", con)
occupancy = pd.read_sql((ROOT / "sql" / "occupancy.sql").read_text(), con)
facts = pd.read_sql((ROOT / "sql" / "listing_facts.sql").read_text(), con)

# One-to-one joins: every listing has exactly one row in `occupancy` and in `facts`, so the row count must not change.
table = (listings.merge(occupancy, on="listing_id", how="left", validate="one_to_one")
         .merge(facts, on="listing_id", how="left", validate="one_to_one"))
assert len(table) == len(listings), f"{len(listings):,} listings before the joins, {len(table):,} after"
assert table["unavailable_share"].notna().all(), "a listing has no calendar nights"
assert table["reviews_per_month"].notna().all(), "a listing is missing from listing_facts.sql"

table.to_parquet(OUT, index=False)
print(f"{OUT.relative_to(ROOT)}: {len(table):,} listings, {table.shape[1]} columns")
print(f"  unavailable share, all listings:       {table['unavailable_share'].mean():.1%}")
print(f"  always unavailable (every night):       {table['always_unavailable'].sum():,} listings")
print(f"  longest unavailable run of 180+ nights: {(table['longest_unavailable_run'] >= 180).sum():,} listings")
