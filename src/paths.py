"""Where each snapshot's files live. Shared by every pipeline script.

Raw files:     data/raw/<snapshot>/       (from `make data`, never edited)
Derived files: data/derived/<snapshot>/   (audit.db, rejected.csv, clean.db, listings_model.parquet)

load_db.py, clean.py and features.py take `--snapshot`, so the September test
snapshot goes through exactly the same loading, cleaning and features as June.
Without it they use the build snapshot, so `make all` runs June as before.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = "2026-06-15"   # the model is built and validated on this snapshot only
TEST = "2026-09-19"    # the locked model is checked on this one, once


def raw(snapshot=BUILD):
    return ROOT / "data" / "raw" / snapshot


def derived(snapshot=BUILD):
    return ROOT / "data" / "derived" / snapshot


def snapshot_from_args(description):
    """Read `--snapshot` from the command line and check its raw files are there."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--snapshot", default=BUILD,
                        help=f"snapshot folder in data/raw/ (default: {BUILD}, the build snapshot)")
    snapshot = parser.parse_args().snapshot
    if not raw(snapshot).is_dir():
        found = sorted(p.name for p in (ROOT / "data" / "raw").glob("*") if p.is_dir())
        sys.exit(f"{raw(snapshot).relative_to(ROOT)} not found. Run `make data` first, "
                 f"or check the date (snapshots in data/raw/: {', '.join(found) or 'none'}).")
    return snapshot
