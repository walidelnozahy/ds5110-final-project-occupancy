-- Facts about each listing and its host that the improved model uses, one row per listing,
-- from the clean tables (data/derived/<snapshot>/clean.db). Run by src/features.py.
--
--   license            the licence text as the host typed it (blank, "Exempt: ...", "STR-...");
--                      src/model.py sorts it into none / exempt / registered
--   host_is_superhost  't', 'f', or NULL when the host's page did not say (7 hosts in June)
--   reviews_per_month  reviews up to the scrape date per month since the first review
--                      (at least one month); 0 for a listing with no reviews.
--                      Inside Airbnb's own column is only in raw_listings; this rebuilds it
--                      from the clean reviews (correlation 0.99997 with theirs in June).
--
-- All three are known on the scrape date, before the calendar nights that make the outcome.
-- reviews_per_month partly measures past bookings (reports/sections/6-limits.md).

SELECT l.listing_id,
       l.license,
       h.host_is_superhost,
       COALESCE(COUNT(r.review_id)
                / MAX(1.0, (julianday(l.last_scraped) - julianday(MIN(r.date))) / 30.4375),
                0) AS reviews_per_month
FROM listings AS l
LEFT JOIN hosts AS h USING (host_id)
LEFT JOIN reviews AS r USING (listing_id)
GROUP BY l.listing_id
