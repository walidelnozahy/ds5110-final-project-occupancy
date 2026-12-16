# Data audit: June 15, 2026 snapshot

`make audit` loads the raw files into `data/derived/2026-06-15/audit.db`, runs the tests, and runs the validation checks (`src/validate.py`). Rows the schema refuses are in `data/derived/2026-06-15/rejected.csv`.

The counts below are written up by hand. Run `python src/quality.py` to print every one of them from the raw files (`quality.py` never fails, it only counts). Run `python src/validate.py` for the pass/fail checks in [Validation checks](#validation-checks). `quality.py` counts the raw files, so it includes the rows the schema refused. `validate.py` counts the rows that were loaded, so a few of its counts are smaller (for example it finds 31,126 reviews with HTML tags, not 31,158).

## Quality findings

### Duplicates

| Problem | Count | What it means |
|---|---|---|
| Exact duplicate rows | 0 in every file | Nothing to drop. |
| Same host id, different details | 4 hosts | Only the profile link (`host_profile_url`) differs: one listing has it empty and another has the full link. The load keeps the first one. The other six host columns never differ. |
| Same host, name and coordinates | 133 listings (45 groups, 7 hosts) | Mostly company hosts like Blueground. Probably different flats in one building, but we can't tell. |
| Same host, name, coordinates, room type, size and bedrooms | 111 listings (41 groups) | A stricter match of the row above. Example: ids 34133759 and 34974052, "Blueground \| Back Bay, gym, doorman, nr t station". Still could be different flats, but less likely. |
| Same reviewer, listing and day | 5 reviews | Probably posted twice. Too few to matter. |
| Same reviewer, listing, day and text | 0 reviews | The 5 above have different text. |

### Rows with no matching listing

| Problem | Count | What it means |
|---|---|---|
| Calendar rows for listings not in the listings file | 13,140 rows (36 listings) | No neighbourhood, so outside our question. Refused. |
| Reviews for listings not in the listings file | 493 | Refused. |
| Calendar rows where max nights < min nights | 89 | Refused. Leaves 3 listings with fewer than 365 days. |

### Encodings

The files are clean UTF-8: no byte-order mark, no broken characters like `Ã©`, no `�`. But the text has leftovers to clean before we use it:

| Problem | Count |
|---|---|
| HTML tags like `<br />` | 1,715 descriptions, 31,158 reviews |
| HTML codes like `&#39;` (e.g. `O&#39;Neal`, `Katie &Amp; Michael`) | 23 reviewer names, 3 descriptions, 6 reviews |
| Not in NFC form (accent stored separately) | 1 review |
| Spaces at the start or end | 6,800 reviews, 2 reviewer names |

### Sentinels (placeholder values)

| Problem | Count | What it means |
|---|---|---|
| `maximum_nights` = 1125 | 1,803 listings, 630,278 calendar rows | Airbnb's default for "no limit", not a real limit. |
| `maximum_nights` = 2147483647 | 9 listings, 2,520 calendar rows | The largest 32-bit number. Also "no limit". |
| `minimum_nights` over 365 | 1 listing, 365 calendar rows | A minimum stay longer than a year. Example: listing 28635984 has a minimum of 400 nights. The 365 is our choice of limit. |
| Placeholder words (`None`, `Na`) instead of empty | 4,379 values | 4,378 are `host_verifications` (every listing) and 1 is `host_about`. Neither column is in our schema, so only the raw file shows them. |
| Columns blank in every row | 12, e.g. `host_since`, `neighbourhood` | Not collected. We can't use them. |
| `license` says "Exempt: ..." | 576 listings | A reason, not a license number. |
| No `review_scores_rating` | 901 listings, all with 0 reviews | Blank means "no reviews yet", not "unknown". The model fills it with the median plus a "rating missing" flag, so it can tell these listings apart (see [Missingness](#missingness)). |

`src/clean.py` turns the `maximum_nights` and `minimum_nights` sentinels into missing values (see [Missingness](#missingness)). The placeholder words are only in columns we don't keep.

### Price parsing

| Problem | Count | What it means |
|---|---|---|
| No price | 685 listings | 199 asked Airbnb for a quote and got "unavailable". |
| Comma in the price, like `$1,200.00` | 154 listings | Removing the `$` alone doesn't make it a number. |
| Price that is not in the form `$1,200.00` | 0 listings | Every price that exists parses. |
| Price of 0 or less | 0 listings | |
| Price comes from a quote for set dates | 3,922 listings | Not a normal nightly rate: 1,315 are monthly averages and 923 include a discount. Hard to compare across listings. |
| More than 2 decimals, like `146.2068965517241379310344828` | 1,451 quotes | Round before using. |
| Under $20 or over $1,000 a night | 72 and 153 listings | Check these before using price. |

## Validation checks

`src/validate.py` runs 17 checks. If any break, it lists them all and exits with status 1, which stops `make audit`.

**Rules across rows and tables that the schema can't check on its own. All 8 pass on the June data.**

1. No listing has more than 365 calendar days.
2. Every calendar date is real and between the first scrape and a year after the last scrape (2026-06-15 to 2027-07-05 here).
3. Every listing has calendar days.
4. Price is at most $10,000 a night.
5. `number_of_reviews` matches the reviews table.
6. A missing rating only happens when there are no reviews.
7. No review is dated after its listing was scraped.
8. No broken characters in names, descriptions or reviews.

**Problems the June data has. All 9 fail on it, on purpose, so `make audit` ends with an error until the data is cleaned.** The counts are of loaded rows.

| # | Rule | Rows that break it |
|---|---|---|
| 9 | No listing repeats another's host, name, location, room type, size and bedrooms | 111 |
| 10 | A host has the same details on every listing | 4 |
| 11 | No HTML tags in names, descriptions or reviews | 32,841 |
| 12 | No HTML entities in names, descriptions or reviews | 27 |
| 13 | `maximum_nights` is never 2147483647 | 2,529 (9 listings, 2,520 calendar rows) |
| 14 | `maximum_nights` is never 1125 | 632,081 (1,803 listings, 630,278 calendar rows) |
| 15 | `minimum_nights` is never over 365 | 366 (1 listing, 365 calendar rows) |
| 16 | No value in `listings.csv.gz` is a placeholder word instead of empty | 4,379 |
| 17 | Every listing has a price | 685 |

Rules 9, 10, 16 and 17 read `raw_listings`, a copy of `listings.csv.gz` as text, because the typed `listings` table no longer shows these problems (the price is a number, only the first version of a host is kept, and `host_verifications` and `host_about` are not columns). Price of 0 or less and a price that isn't a number are counted in `quality.py` (both 0), not checked here.

`tests/test_validate.py` has two parts. Part 1 breaks 5 of rules 1 to 8 on a copy of the real database and checks each one gets caught. Part 2 uses a tiny database: clean data passes all 17 rules, each of rules 9 to 17 fails when broken and no other rule does, and the script exits with status 1 on bad data and 0 on good data.

## Missingness

`src/clean.py` turns the sentinels above into missing values, and `src/model.py` fills the gaps inside its scikit-learn pipeline, so each fill is learned from the training folds only. For each key variable: why it is missing, and what we do about it. The way to check is the Week 8 one: compare listings with and without the value. If they differ on something we can see, the gaps are not random.

| Variable | Missing | Why | What we do |
|---|---|---|---|
| `price` | 685 listings | Inside Airbnb gets the price by asking Airbnb for a quote on open dates. A listing with no open dates gets no quote. Listings without a price are unavailable on 73.4% of nights, against 34.6% for the rest, so the gaps are not random: they come from the outcome itself. All 341 always-unavailable listings are among them. | The model leaves out the 341, which leaves 344 gaps. They are filled with the median, with **no** "price missing" flag: the flag would hand the model a symptom of the answer. The median fill is biased for these listings, so we refit the model without price: the scores barely move (R² −0.006 with price, −0.004 without; mean absolute error 0.241 for both), so the fill does not drive the result. |
| `bedrooms` | 1,261 listings | Mostly left blank for private rooms (779 of 1,276, against 480 of 3,003 entire homes). Unavailability is the same with or without it (41.7% and 40.3%). Room type is in the model, so the gaps look random once room type is known. New listings will have the same blanks. | Median fill plus a "bedrooms missing" flag. |
| `review_scores_rating` | 901 listings | All have 0 reviews (validation check 6): no reviews yet, not an unknown rating. New listings will have the same gap. | Median fill plus a "rating missing" flag. `number_of_reviews` is also in the model. |
| `maximum_nights` | 1,812 listings | Set to missing by `clean.py`: 1125 and 2147483647 mean "no limit". | Not used as a number. A `no_max_limit` flag keeps the information. |
| `minimum_nights` | 1 listing | Set to missing by `clean.py`: 400 nights is not a real minimum. | Median fill. |
| `description` | 59 listings | No description written. | Counted as 0 words for the text feature. |

## What this data cannot answer

Our research question asks how calendar unavailability varies across seasons and neighbourhoods among Boston Airbnb listings in the June 15, 2026 snapshot. Four structural limits in the data restrict what we can conclude:

* **Unavailable nights are not necessarily bookings:** Across the **4,378** listings loaded in `audit.db`, **40.7%** of all listing-nights are marked unavailable (`available = 'f'`), with **341** listings marked 100% unavailable for the entire window and **133** marked 0% unavailable. Inside Airbnb cannot distinguish a confirmed guest reservation from a date a host blocked for personal use, maintenance, or seasonal closure. As a result, our metric measures *calendar unavailability*, which systematically overstates true guest occupancy.
* **Season and distance from the scrape date are confounded:** The snapshot calendar covers future dates from **2026-06-15** to **2027-07-05**, and unavailability does not simply drop off with lead time—it falls from **69.5%** in June 2026 to **30.0%** in November 2026 and **32.9%** in January 2027, then rises again to **50.5%** in April 2027 and **54.3%** in June 2027. Because every date in a single snapshot has both a calendar season and a fixed distance from June 15, we cannot tell how much of that pattern reflects seasonal demand versus booking horizons or hosts not yet opening far-out dates. In addition, **846** listings have calendars starting on **July 6** rather than June 15 because they were scraped later, so their 12-month window covers different dates from the rest.
* **Only live, publicly visible listings are included:** Inside Airbnb scrapes public listing pages rather than sampling Airbnb's internal database. The snapshot contains **4,378** listings in `listings.csv.gz` (36 additional IDs appear in `calendar.csv.gz` with no listing or neighbourhood record and are excluded from `audit.db`), and omits any Boston properties that were paused, unlisted, removed, or hidden on the scrape date. Our findings apply only to publicly visible listings in the snapshot, not the full Boston short-term rental market.
* **No nightly pricing in the calendar:** The `calendar.csv.gz` file contains only five columns (`listing_id`, `date`, `available`, `minimum_nights`, `maximum_nights`) and has no `price` column at all. Because there is no date-level pricing across the year, we cannot estimate revenue, measure seasonal price surges, or test how nightly price changes relate to seasonal unavailability.
