-- Our measure, one row per listing, from the clean calendar (data/derived/clean.db).
-- Run by src/features.py.
--
--   unavailable_share        share of the listing's calendar nights marked unavailable ('f')
--   always_unavailable       1 if every night is unavailable (probably blocked by the host, not booked)
--   longest_unavailable_run  the longest run of back-to-back unavailable nights
--
-- Unavailable does not mean booked: a host can block dates too (reports/audit.md, limit 1).
-- longest_unavailable_run shows the difference: bookings come as short runs, a closed
-- calendar as one long run. It describes the measure. It is never a model feature,
-- because it is built from the same nights as the outcome.

WITH nights AS (
  -- LAG (Week 7) looks at the listing's previous night. A night starts a new run
  -- when its value differs from the night before (or when it is the first night).
  SELECT listing_id, date, available,
         CASE WHEN available = LAG(available) OVER (PARTITION BY listing_id ORDER BY date)
              THEN 0 ELSE 1 END AS starts_run
  FROM calendar
),
numbered AS (
  -- A running total of run starts gives every night the number of its run.
  SELECT listing_id, available,
         SUM(starts_run) OVER (PARTITION BY listing_id ORDER BY date) AS run_number
  FROM nights
),
unavailable_runs AS (
  SELECT listing_id, run_number, COUNT(*) AS run_nights
  FROM numbered
  WHERE available = 'f'
  GROUP BY listing_id, run_number
),
longest AS (
  SELECT listing_id, MAX(run_nights) AS longest_unavailable_run
  FROM unavailable_runs
  GROUP BY listing_id
)
SELECT c.listing_id,
       COUNT(*)                              AS calendar_nights,
       AVG(c.available = 'f')                AS unavailable_share,
       MIN(c.available = 'f')                AS always_unavailable,
       COALESCE(l.longest_unavailable_run, 0) AS longest_unavailable_run
FROM calendar AS c
LEFT JOIN longest AS l USING (listing_id)   -- one-to-one: at most one row per listing in `longest`
GROUP BY c.listing_id;
