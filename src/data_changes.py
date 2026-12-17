"""What changed between the June build snapshot and the September test snapshot.

Run it with `python src/data_changes.py`, after load_db.py, clean.py and
features.py have run on both snapshots (`--snapshot 2026-09-19` for September).
Before we trust a September score we need to know how the September files
differ from June. Changes nothing but the file it writes.

In:  data/raw/<snapshot>/                              (listings, calendar, reviews)
     data/derived/<snapshot>/rejected.csv, audit.db     (from src/load_db.py)
     data/derived/<snapshot>/listings_model.parquet     (from src/features.py)
Out: results/data_changes.csv   one row per check: check, june, september, change
     results/metrics.json → "data"  the counts the report quotes (other blocks are kept)

`change` is September minus June. The first rows compare the snapshots as a
whole (row counts, listings in both, new and dropped listings, columns). The
rest are every count from src/quality.py, run once per snapshot. Where a row
says "only in this snapshot", the June number is what September dropped and
the September number is what it added.
"""
import json
import sys

import pandas as pd

import paths    # src/paths.py
import quality  # src/quality.py

JUNE, SEPTEMBER = paths.BUILD, paths.TEST
OUT = paths.ROOT / "results" / "data_changes.csv"


def read_snapshot(snapshot):
    """The parts of one snapshot that the overview needs."""
    raw, model_table = paths.raw(snapshot), paths.derived(snapshot) / "listings_model.parquet"
    if not model_table.exists():
        sys.exit(f"{model_table.relative_to(paths.ROOT).as_posix()} not found. Run load_db.py, clean.py "
                 f"and features.py with --snapshot {snapshot} first.")
    listings = pd.read_csv(raw / "listings.csv.gz", dtype=str, keep_default_na=False)
    return {
        "listings": listings,
        "calendar_rows": len(pd.read_csv(raw / "calendar.csv.gz", usecols=["listing_id"])),
        "review_rows": len(pd.read_csv(raw / "reviews.csv.gz", usecols=["listing_id"])),
        "model": pd.read_parquet(model_table, columns=["listing_id", "always_unavailable"]),
        "blank_columns": {c for c in listings.columns if listings[c].eq("").all()},
    }


def overview(june, september):
    """Rows that compare the two snapshots as a whole: (check, june, september)."""
    ids = {name: set(s["listings"]["id"]) for name, s in [("june", june), ("september", september)]}
    columns = {name: set(s["listings"].columns) for name, s in [("june", june), ("september", september)]}
    both = len(ids["june"] & ids["september"])

    def per_snapshot(check, value):
        return check, value(june), value(september)

    return [
        per_snapshot("rows in listings.csv.gz", lambda s: len(s["listings"])),
        per_snapshot("rows in calendar.csv.gz", lambda s: s["calendar_rows"]),
        per_snapshot("rows in reviews.csv.gz", lambda s: s["review_rows"]),
        per_snapshot("hosts in listings.csv.gz", lambda s: s["listings"]["host_id"].nunique()),
        ("listings in both snapshots", both, both),
        ("listings only in this snapshot (June: dropped by September; September: new)",
         len(ids["june"] - ids["september"]), len(ids["september"] - ids["june"])),
        per_snapshot("columns in listings.csv.gz", lambda s: s["listings"].shape[1]),
        ("listings columns only in this snapshot (June: removed; September: added)",
         len(columns["june"] - columns["september"]), len(columns["september"] - columns["june"])),
        per_snapshot("listings in the modelling table (loaded and cleaned)", lambda s: len(s["model"])),
        per_snapshot("listings unavailable every night (left out of the finding)",
                     lambda s: int(s["model"]["always_unavailable"].sum())),
        per_snapshot("listings in the finding (at least one open night)",
                     lambda s: int((s["model"]["always_unavailable"] == 0).sum())),
    ]


print(f"Reading {JUNE} and {SEPTEMBER}...")
june, september = read_snapshot(JUNE), read_snapshot(SEPTEMBER)
rows = overview(june, september)

# Every quality count, in quality.py's order. A check that only one snapshot has (e.g. a
# placeholder word found in one column in one snapshot only) is 0 in the other.
quality_june = quality.count_problems(JUNE, verbose=False)
quality_september = quality.count_problems(SEPTEMBER, verbose=False)
checks = list(quality_june) + [c for c in quality_september if c not in quality_june]
rows += [(c, quality_june.get(c, 0), quality_september.get(c, 0)) for c in checks]

table = pd.DataFrame(rows, columns=["check", "june", "september"])
table["change"] = table["september"] - table["june"]
OUT.parent.mkdir(exist_ok=True)
table.to_csv(OUT, index=False)

# The counts the report quotes, in results/metrics.json (the other blocks are kept):
#   "data": June, September and change for each check below, e.g. {{data.listings.june:,}} (§2)
#   "september_data": a few September counts, e.g. {{september_data.refused}} (§5)
REPORT_KEYS = {
    "listings": "rows in listings.csv.gz",
    "calendar_rows": "rows in calendar.csv.gz",
    "reviews": "rows in reviews.csv.gz",
    "hosts": "hosts in listings.csv.gz",
    "listings_in_both": "listings in both snapshots",
    "listings_only_here": "listings only in this snapshot (June: dropped by September; September: new)",
    "model_table": "listings in the modelling table (loaded and cleaned)",
    "always_unavailable": "listings unavailable every night (left out of the finding)",
    "finding_listings": "listings in the finding (at least one open night)",
    "refused": "listings refused by the schema",
    "orphan_calendar_listings": "listings behind those rows",
    "no_max_limit": "listings with maximum_nights = 1125 (Airbnb's 'no limit')",
    "no_price": "listings with no price",
    "no_rating": "listings with no rating",
    "price_from_quote": "listings whose price comes from a quote for set dates",
    "exempt_licence": "licenses that say 'Exempt: ...'",
}
by_check = table.set_index("check")
METRICS = paths.ROOT / "results" / "metrics.json"
metrics = json.loads(METRICS.read_text(encoding="utf-8")) if METRICS.exists() else {}
metrics["data"] = {key: {col: int(by_check.loc[check, col]) for col in ["june", "september", "change"]}
                   for key, check in REPORT_KEYS.items()}
metrics["september_data"] = {
    "listings_in_file": int(by_check.loc["rows in listings.csv.gz", "september"]),
    "refused": int(by_check.loc["listings refused by the schema", "september"]),
    "loaded": int(by_check.loc["listings in the modelling table (loaded and cleaned)", "september"]),
    "always_unavailable": int(by_check.loc["listings unavailable every night (left out of the finding)", "september"]),
}
METRICS.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

print(f"\n{OUT.relative_to(paths.ROOT).as_posix()}: {len(table)} checks, "
      f"{(table['change'] != 0).sum()} changed between {JUNE} and {SEPTEMBER}\n")
with pd.option_context("display.max_colwidth", 90, "display.width", 200):
    print(table[table["change"] != 0].to_string(index=False))

# The counts say how many columns are blank in every row; the names say which.
became_blank = sorted(september["blank_columns"] - june["blank_columns"])
no_longer_blank = sorted(june["blank_columns"] - september["blank_columns"])
print(f"\nlistings columns blank in every row in {SEPTEMBER} but not {JUNE}: {', '.join(became_blank) or 'none'}")
print(f"listings columns blank in every row in {JUNE} but not {SEPTEMBER}: {', '.join(no_longer_blank) or 'none'}")
