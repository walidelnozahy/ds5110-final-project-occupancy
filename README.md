# Boston short-term rentals: occupancy

DS 5110 final project, Fall 2026, Occupancy track. We use Inside Airbnb's public Boston data to look at how booked short-term rental listings are across seasons and neighbourhoods, and how sure we can be about it.

## Question

Among Boston Airbnb listings included in the June 15, 2026 snapshot, how does calendar unavailability vary across seasons and neighbourhoods, and how uncertain are these estimates? The target population consists of Boston listings appearing in this snapshot with valid calendar records. We measure each listing's unavailable-night proportion using the available field in calendar.csv.gz and identify neighbourhoods using neighbourhood_cleansed in listings.csv.gz. We will compare seasonal and neighbourhood-level differences and estimate uncertainty using bootstrap confidence intervals. Inside Airbnb explains that unavailable dates may represent either confirmed bookings or dates blocked by hosts. Therefore, our analysis measures calendar unavailability rather than actual guest occupancy and cannot establish how frequently properties are truly rented.

## Finding

Among the 4,037 Boston listings in the June 15, 2026 snapshot with at least one open night, the average listing is unavailable on 35.7% of its calendar nights (95% interval 32.8% to 38.6%), and it depends strongly on the neighbourhood: highest in Beacon Hill at 50.4% (35.9% to 58.3%), lowest in Chinatown at 18.3% (6.0% to 30.3%). The intervals resample hosts, because one host's listings move together. The pattern held on the September 19, 2026 test snapshot: 34.7% overall (32.2% to 37.5%), with Beacon Hill still highest and Chinatown still lowest. Listing features (price, size, room type, reviews, host size and more) barely predict a new host's unavailability better than guessing the average, so the finding is descriptive. Unavailable means booked **or** blocked by the host, so every share is an upper limit on real bookings, and it covers only listings live on Airbnb on the scrape dates. The full report is [`reports/final_report.pdf`](reports/final_report.pdf), and the plain-language page is in [`docs/`](docs/index.md).

## How to run

You need Python 3.14, `git` and `make`.

```bash
git clone https://github.com/walidelnozahy/ds5110-final-project-occupancy.git
cd ds5110-final-project-occupancy
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
make all
```

Run commands inside the activated `.venv`, so `python` is the project's Python.

### What `make all` does and produces

`make all` rebuilds everything from the raw snapshots: data, audit tests, model, finding, failure analysis, EDA plots, the September checks, the site and the report:

1. **`make data` (`src/download_data.py`):** downloads 8 files into `data/raw/` (listings, calendar, reviews, and neighbourhood map for `2026-06-15` and `2026-09-19`) and checks each file against `MANIFEST.sha256`. Existing valid files are kept and never overwritten; if Inside Airbnb drops a file, it falls back to our [`data-v1` release](https://github.com/walidelnozahy/ds5110-final-project-occupancy/releases/tag/data-v1). To test the backup copy on its own: `python src/download_data.py --from-release`.
2. **Load & tests (`src/load_db.py`, `tests/test_row_counts.py`, `tests/test_validate.py`):** builds `data/derived/2026-06-15/audit.db` from the June 15 snapshot using `sql/schema.sql`, logs rejected rows to `data/derived/2026-06-15/rejected.csv`, and verifies row counts and validation unit tests.
3. **Cleaning & checks (`src/clean.py`):** builds `data/derived/2026-06-15/clean.db` (fixing HTML tags/entities, `maximum_nights` sentinels, and `minimum_nights > 365`) and runs `src/validate.py` on the cleaned tables.
4. **Occupancy measure (`src/features.py`, `sql/occupancy.sql`):** computes each listing's unavailable share and `always_unavailable` flag in SQL, adds the licence, superhost status and reviews per month (`sql/listing_facts.sql`), and writes `data/derived/2026-06-15/listings_model.parquet`.
5. **Baseline and improved model & finding (`src/model.py`):** fits the baseline linear regression and the improved one (plus host size, reviews per month, superhost, licence status and a room type × size interaction), scored on 5 folds split by host, and the host-clustered bootstrap intervals, writing `reports/model_scores.csv`, `reports/neighbourhood_unavailability.csv`, and `reports/finding.txt`. It also saves the locked improved model, fitted on all June listings, to `data/derived/model.joblib`, the scores and finding to `results/metrics.json` (`build`), one out-of-fold prediction per listing to `results/predictions.csv`, and the residual plots to `reports/figures/residuals.png`.
6. **Failure modes (`src/failure_modes.py`):** mean residuals by room type, host size, neighbourhood and predicted share, in `results/residuals_by_group.csv` and `reports/figures/residuals_by_group.png`.
7. **EDA plots (`src/eda.py`):** generates the 11 distribution and pairwise plots plus `reports/eda/README.md` in `reports/eda/`.
8. **September snapshot (`make september`, `src/data_changes.py`, `src/seasons.py`):** builds the September modelling table the same way as June, writes what changed since June (`results/data_changes.csv`) and the share by month for both snapshots (`reports/figures/seasons_by_month.png`).
9. **Site and report (`src/site_figure.py`, `src/build_report.py`):** writes `docs/index.md` and its figure, then fills the report sections from `results/metrics.json` and builds `reports/final_report.pdf`.

`make all` does not rerun the September test of the locked model: that ran once, with `make test-snapshot` (`src/evaluate.py`) at commit `f32f6cc`, and its result is saved in `results/metrics.json` → `test`, as the brief asks.

### Other Make targets

- **`make model`:** runs only `src/clean.py`, `src/features.py`, and `src/model.py` for quick reruns once `data/derived/2026-06-15/audit.db` exists.
- **`make failure-modes`:** where the model fails, from its out-of-fold June predictions (`results/predictions.csv`): mean residuals with host-resampled 95% intervals by room type, host size, the 10 largest neighbourhoods and fifths of the predicted share, in `results/residuals_by_group.csv` and `reports/figures/residuals_by_group.png`, and the same numbers in `results/metrics.json` → `failure` for the report. Needs `make model` first. `make all` runs it too.
- **`make audit`:** runs `make data`, loads `data/derived/2026-06-15/audit.db`, runs the tests in `tests/`, and runs `src/validate.py` directly on the uncleaned June 15 data. It stops with exit status 1 on purpose because 9 of the 17 rules fail on the raw snapshot (documented in `reports/audit.md`). `make all` does not stop because of this raw-data failure. To print every count in `reports/audit.md` from the raw files, run `python src/quality.py` (add `--snapshot 2026-09-19` for September).
- **`make june` / `make september`:** load, clean and build the modelling table for one snapshot, in `data/derived/2026-06-15/` or `data/derived/2026-09-19/`. September goes through exactly the same steps as June. `make september` is the one place that builds September; targets that need it depend on it.
- **`make data-changes`:** runs `make june` and `make september`, then writes `results/data_changes.csv`: June vs September for every check (row counts, new and dropped listings, columns, every quality count). Works on a fresh clone. `make all` runs it too.
- **`make seasons`:** runs `make june` and `make september`, then writes `results/seasons.csv` and `reports/figures/seasons_by_month.png`: the mean unavailable share per calendar month for each snapshot, with 95% intervals that resample hosts, on the same listings as the finding. Not used in the model. `make all` runs it too.

- **`make test-snapshot`:** runs `src/evaluate.py` to score the locked model once on the held-out September 19, 2026 snapshot, writes `results/metrics.json` -> `test` (with commit hash and `held` flag), and generates `reports/figures/june_vs_september.png`.
- **`make site`:** runs `src/site_figure.py` to generate the plain-language website page and figure in `docs/` (`docs/index.md` and `docs/neighbourhood_unavailability.png`).
- **`make report`:** runs `src/build_report.py` to assemble `reports/sections/*.md`, fill `{{...}}` values from `results/metrics.json`, verify body word count (max 2,500), and build `reports/final_report.pdf`.

**Windows:** `make` isn't installed by default. Either run the commands in WSL, or run the scripts in order: `python src/download_data.py`, `python src/load_db.py`, `python tests/test_row_counts.py`, `python tests/test_validate.py`, `python src/clean.py`, `python src/features.py`, `python src/model.py`, and `python src/eda.py`.

**Another snapshot:** `load_db.py`, `clean.py` and `features.py` take `--snapshot` (default `2026-06-15`), so the September test snapshot goes through exactly the same steps and lands in its own folder, `data/derived/2026-09-19/`:

```
python src/load_db.py --snapshot 2026-09-19
python src/clean.py --snapshot 2026-09-19
python src/features.py --snapshot 2026-09-19
```

If the snapshot is missing a column the load needs, or its clean data breaks a check, the script stops and says which. It never fixes the data silently.

## Data

[Inside Airbnb](https://insideairbnb.com/get-the-data/), Boston. Build snapshot 2026-06-15, test snapshot 2026-09-19. Details are in the data card, [`data/README.md`](data/README.md).

Data from Inside Airbnb (https://insideairbnb.com), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Team

| Role (Nov 16–23) | Name | Contribution to this milestone |
|---|---|---|
| Delivery lead | Walid Elnozahy | Repo skeleton, `make data`, `MANIFEST.sha256` and the data release ([PR #5](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/5)); reviewed the data card and fixed the question format and data card details ([PR #9](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/9)) |
| Data lead | Max Goldmuntz | Drafted the data card (`data/README.md`), including source provenance, occupancy-specific limitations, and checksum verification documentation. ([PR #8](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/8), [PR #7](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/7)) |
| Model lead | Ziang Chen | Structured and outlined the research question. Verified contribution by the delivery head. ([PR #6](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/6)) Finished validation suite and built on audit.md. |

| Role (Nov 23–Dec 7) | Name | Contribution to this milestone |
|---|---|---|
| Data lead | Walid Elnozahy | Schema, load script and `make audit` ([PR #15](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/15)); reviews on [PR #16](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/16) and [PR #17](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/17) |
| Model lead | Max Goldmuntz | Wrote "What this data cannot answer" in `reports/audit.md` ([PR #16](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/16)), ran fresh-clone audit check, and tagged `v0.2-audit` |
| Delivery lead | Ziang Chen | Quality findings and validation checks for the data audit ([PR #17](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/17)) |

| Role (Dec 7–17) | Name | Contribution to this milestone |
|---|---|---|
| Delivery lead | Max Goldmuntz | Wired `make all` and `make model` and updated `README.md` ([PR #24](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/24), [Issue #20](https://github.com/walidelnozahy/ds5110-final-project-occupancy/issues/20)); fresh-clone reviews on [PR #22](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/22) and [PR #23](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/23). tagged v0.3-prototype|
| Data lead | Ziang Chen | Exploratory plots of the modelling table in `reports/eda/` ([PR #22](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/22)); review on [PR #23](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/23) |
| Model lead | Walid Elnozahy | Cleaning, occupancy measure, baseline model, and host-clustered bootstrap finding ([PR #21](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/21), [PR #23](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/23)); reviews on [PR #22](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/22) and [PR #24](https://github.com/walidelnozahy/ds5110-final-project-occupancy/pull/24) |

## AI use

Milestone 4 contributions and AI use, per person and with pull-request links, are in report section 7 (`reports/sections/7-contributions.md`).

- **Walid:** used Claude to help plan the milestone, write the setup code and review our work. I reviewed and tested everything.
- **Ziang**: Used ChatGPT to clarify and explain the research question. I reviewed and wrote the whole section by hand by myself.
- **Max:** used Gemini to help outline and edit the data card and limits section, and for Git workflow help. I ran the data checks and reviewed everything.
