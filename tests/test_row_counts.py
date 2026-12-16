"""Row-count tests for data/derived/2026-06-15/audit.db (`make audit`).

1. No row goes missing: raw rows = loaded + rejected, for every table.
2. Every join has the cardinality we expect, so the row count before and
   after the join is the same (Week 4: check row counts before and after).
"""
import csv
import gzip
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import paths  # noqa: E402  (src/paths.py)

RAW = paths.raw()
con = sqlite3.connect(paths.derived() / "audit.db")
failures = []


def count(sql):
    return con.execute(sql).fetchone()[0]


def check(ok, message):
    print(("ok    " if ok else "FAIL  ") + message)
    if not ok:
        failures.append(message)


def raw_rows(name):
    with gzip.open(RAW / name, "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


with open(paths.derived() / "rejected.csv", newline="", encoding="utf-8") as f:
    rejected = [r["table"] for r in csv.DictReader(f)]

# 1. raw = loaded + rejected
listings = raw_rows("listings.csv.gz")
raw = {
    "neighbourhoods": len(json.loads((RAW / "neighbourhoods.geojson").read_text())["features"]),
    "listings": len(listings),
    "calendar": len(raw_rows("calendar.csv.gz")),
    "reviews": len(raw_rows("reviews.csv.gz")),
}
for table, n_raw in raw.items():
    loaded, refused = count(f"SELECT COUNT(*) FROM {table}"), rejected.count(table)
    check(n_raw == loaded + refused,
          f"{table}: {n_raw:,} raw rows = {loaded:,} loaded + {refused:,} rejected")

# Hosts are built from listings: one row per distinct host_id.
n_hosts = len({r["host_id"] for r in listings})
check(count("SELECT COUNT(*) FROM hosts") == n_hosts, f"hosts: one row for each of the {n_hosts:,} host_ids in listings")

# 2. Every join is many-to-one, so joining keeps the row count of the left table.
joins = [
    ("listings", "hosts", "host_id"),
    ("listings", "neighbourhoods", "neighbourhood"),
    ("calendar", "listings", "listing_id"),
    ("reviews", "listings", "listing_id"),
]
for child, parent, key in joins:
    before = count(f"SELECT COUNT(*) FROM {child}")
    after = count(f"SELECT COUNT(*) FROM {child} JOIN {parent} USING ({key})")
    check(before == after, f"{child} -> {parent} (many-to-one on {key}): {before:,} rows before, {after:,} after")

if failures:
    sys.exit(f"\n{len(failures)} row-count test(s) failed.")
print("\nAll row-count tests passed.")
