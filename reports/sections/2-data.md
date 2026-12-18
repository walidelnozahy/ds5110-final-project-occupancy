# 2. Data

**Source.** Inside Airbnb's Boston files (`listings`, `calendar`, `reviews`; <https://insideairbnb.com>, CC BY 4.0). One row is one listing; the outcome comes from its calendar (§3).

| Snapshot | Role | Listings | Hosts | Calendar rows | Reviews |
|---|---|---|---|---|---|
| June 15, 2026 | build | {{data.listings.june:,}} | {{data.hosts.june:,}} | {{data.calendar_rows.june:,}} | {{data.reviews.june:,}} |
| September 19, 2026 | test | {{data.listings.september:,}} | {{data.hosts.september:,}} | {{data.calendar_rows.september:,}} | {{data.reviews.september:,}} |

June is used for the audit, cleaning, model choice and the finding; September is run once, with the code locked, so a later quarter stays unseen until the final test. The course suggests December 2025, but the project brief lets a team choose an earlier quarter.

**Main audit problems** (full counts: [`reports/audit.md`](reports/audit.md)):

- *Unavailable is not booked.* {{data.always_unavailable.june}} listings are unavailable every night, which looks like a closed calendar. They are left out, leaving {{data.finding_listings.june:,}}.
- *Sentinels.* `maximum_nights` of 1125 ({{data.no_max_limit.june:,}} listings) or 2147483647 means "no limit"; they become missing, with a `no_max_limit` flag.
- *Price.* {{data.no_price.june}} listings have no price (no open dates, so no quote), and {{data.price_from_quote.june:,}} prices are quotes for set dates, not a nightly rate.
- *Ratings.* {{data.no_rating.june}} are blank because the listing has no reviews yet.
- *Orphans.* {{data.orphan_calendar_listings.june}} listing IDs are in the calendar but not the listings file; left out.

**What the data cannot answer:** (1) whether a night was booked or blocked, so every share is an upper limit on bookings; (2) season apart from booking lead time, since a later month is also further from the scrape date; (3) the whole market, since only listings live on the scrape date are collected; (4) prices by date, since the calendar has none.

**What changed in September** ([`results/data_changes.csv`](results/data_changes.csv)). Same columns; {{data.listings_in_both.june:,}} listings in both, {{data.listings_only_here.june}} dropped, {{data.listings_only_here.september}} new. The schema refuses {{data.refused.september}} September listings (none in June) whose `minimum_nights` is blank, with their calendar rows and reviews. Listings unavailable every night rose from {{data.always_unavailable.june}} to {{data.always_unavailable.september}}, and listings with no price from {{data.no_price.june}} to {{data.no_price.september}}, so the September test covers {{data.finding_listings.september:,}} listings, more of them with a filled-in price.
