.PHONY: data audit model data-changes all

# Download the raw snapshots into data/raw/ and check them against MANIFEST.sha256.
# Phony: it runs every time, so the checksums are checked every time.
data:
	python src/download_data.py

# Rebuild data/derived/2026-06-15/audit.db from the June 15 raw files, then run the checks.
# validate.py ends with an error for as long as the June data breaks a rule.
audit: data
	python src/load_db.py
	python tests/test_row_counts.py
	python tests/test_validate.py
	python src/validate.py

# Clean the data, compute the occupancy measure, and run the baseline model and finding.
model:
	python src/clean.py
	python src/features.py
	python src/model.py

# Build the September test snapshot with the same load, clean and features as June,
# then compare it with June check by check: results/data_changes.csv.
# Needs June built first (make audit and make model, or make all).
data-changes: data
	python src/load_db.py --snapshot 2026-09-19
	python src/clean.py --snapshot 2026-09-19
	python src/features.py --snapshot 2026-09-19
	python src/data_changes.py

# Run the full prototype pipeline from raw data through model, finding, EDA plots,
# and the September data check (results/data_changes.csv).
# Builds audit.db and runs the tests first, without stopping on the expected raw-data
# failure in src/validate.py.
all: data
	python src/load_db.py
	python tests/test_row_counts.py
	python tests/test_validate.py
	python src/clean.py
	python src/features.py
	python src/model.py
	python src/eda.py
	python src/load_db.py --snapshot 2026-09-19
	python src/clean.py --snapshot 2026-09-19
	python src/features.py --snapshot 2026-09-19
	python src/data_changes.py
