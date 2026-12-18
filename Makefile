.PHONY: data audit model june september data-changes seasons site report test-snapshot all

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

# Where the model fails: out-of-fold residuals by room type, host size, the 10 largest
# neighbourhoods and fifths of the predicted share, each with a host-resampled 95% interval.
# Writes results/residuals_by_group.csv, reports/figures/residuals_by_group.png and
# results/metrics.json -> failure. June only.
.PHONY: failure-modes
failure-modes:
	python src/failure_modes.py

# Score the locked model once on the held-out September 2026 snapshot.
test-snapshot:
	python src/evaluate.py

# Load, clean and build the modelling table for the June build snapshot:
# data/derived/2026-06-15/.
june: data
	python src/load_db.py
	python src/clean.py
	python src/features.py

# The same steps, unchanged, for the September test snapshot: data/derived/2026-09-19/.
# The one place that builds September; every target that needs it depends on this one.
september: data
	python src/load_db.py --snapshot 2026-09-19
	python src/clean.py --snapshot 2026-09-19
	python src/features.py --snapshot 2026-09-19

# Compare September with June check by check: results/data_changes.csv, and the
# counts the report quotes in results/metrics.json -> data.
# Builds both snapshots first, so it works on a fresh clone.
data-changes: june september
	python src/data_changes.py

# Unavailable share by calendar month for both snapshots, with host-resampled intervals:
# results/seasons.csv and reports/figures/seasons_by_month.png. Not used in the model.
# Builds both snapshots first, so it works on a fresh clone.
seasons: june september
	python src/seasons.py

# Build the plain-language website page and figure in docs/.
site:
	python src/site_figure.py

# Build the final PDF report from reports/sections/*.md and results/metrics.json.
report:
	python src/build_report.py

# Run the full pipeline from raw data through model, finding, EDA plots, the September
# data check, seasons, site, and report. Builds audit.db and runs the tests first, without
# stopping on the expected raw-data failure in src/validate.py.
all: data
	python src/load_db.py
	python tests/test_row_counts.py
	python tests/test_validate.py
	python src/clean.py
	python src/features.py
	python src/model.py
	python src/failure_modes.py
	python src/eda.py
	$(MAKE) september
	python src/evaluate.py
	python src/data_changes.py
	python src/seasons.py
	python src/site_figure.py
	python src/build_report.py
