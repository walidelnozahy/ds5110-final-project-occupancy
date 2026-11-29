.PHONY: data audit

# Download the raw snapshots into data/raw/ and check them against MANIFEST.sha256.
# Phony: it runs every time, so the checksums are checked every time.
data:
	python src/download_data.py

# Rebuild data/derived/audit.db from the June 15 raw files, then run the checks.
audit: data
	python src/load_db.py
	python tests/test_row_counts.py
