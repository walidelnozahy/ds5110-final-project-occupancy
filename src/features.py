"""Build the modelling table: one row per listing (`make model`).

In:  data/derived/clean.db                (from src/clean.py)
     sql/occupancy.sql                    (our measure, per listing)
Out: data/derived/listings_model.parquet
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DB = ROOT / "data" / "derived" / "clean.db"
OUT = ROOT / "data" / "derived" / "listings_model.parquet"

LISTING_COLUMNS = ["listing_id", "host_id", "neighbourhood", "room_type", "accommodates", "bedrooms",
                   "price", "minimum_nights", "maximum_nights", "no_max_limit", "number_of_reviews",
                   "review_scores_rating", "description"]

con = sqlite3.connect(CLEAN_DB)
listings = pd.read_sql(f"SELECT {', '.join(LISTING_COLUMNS)} FROM listings", con)
occupancy = pd.read_sql((ROOT / "sql" / "occupancy.sql").read_text(), con)

# One-to-one join: every listing has exactly one row in `occupancy`, so the row count must not change.
table = listings.merge(occupancy, on="listing_id", how="left", validate="one_to_one")
assert len(table) == len(listings), f"{len(listings):,} listings before the join, {len(table):,} after"
assert table["unavailable_share"].notna().all(), "a listing has no calendar nights"

table.to_parquet(OUT, index=False)
print(f"{OUT.relative_to(ROOT)}: {len(table):,} listings, {table.shape[1]} columns")
print(f"  unavailable share, all listings:       {table['unavailable_share'].mean():.1%}")
print(f"  always unavailable (every night):       {table['always_unavailable'].sum():,} listings")
print(f"  longest unavailable run of 180+ nights: {(table['longest_unavailable_run'] >= 180).sum():,} listings")
