-- Schema for the June 15 snapshot. Every constraint is a claim about the data.
-- Booleans stay as Inside Airbnb writes them: 't' or 'f'.
PRAGMA foreign_keys = ON;

CREATE TABLE neighbourhoods (
  neighbourhood TEXT PRIMARY KEY
) STRICT;

-- One row per host. Listings only keep host_id.
CREATE TABLE hosts (
  host_id                   INTEGER PRIMARY KEY,
  host_name                 TEXT,
  host_since                TEXT,
  host_location             TEXT,
  host_profile_url          TEXT,
  host_is_superhost         TEXT CHECK (host_is_superhost IN ('t','f')),
  host_identity_verified    TEXT CHECK (host_identity_verified IN ('t','f')),
  host_total_listings_count INTEGER CHECK (host_total_listings_count >= 0)
) STRICT;

CREATE TABLE listings (
  listing_id             INTEGER PRIMARY KEY,
  host_id                INTEGER NOT NULL REFERENCES hosts(host_id),
  neighbourhood          TEXT    NOT NULL REFERENCES neighbourhoods(neighbourhood),
  name                   TEXT,
  description            TEXT,
  latitude               REAL    NOT NULL CHECK (latitude BETWEEN 42 AND 43),
  longitude              REAL    NOT NULL CHECK (longitude BETWEEN -72 AND -70),
  property_type          TEXT,
  room_type              TEXT    NOT NULL CHECK (room_type IN ('Entire home/apt','Private room','Hotel room','Shared room')),
  accommodates           INTEGER NOT NULL CHECK (accommodates >= 1),
  bedrooms               INTEGER CHECK (bedrooms >= 0),
  price                  REAL    CHECK (price > 0),
  minimum_nights         INTEGER NOT NULL CHECK (minimum_nights >= 1),
  maximum_nights         INTEGER NOT NULL CHECK (maximum_nights >= minimum_nights),
  has_availability       TEXT    CHECK (has_availability IN ('t','f')),
  availability_365       INTEGER NOT NULL CHECK (availability_365 BETWEEN 0 AND 365),
  number_of_reviews      INTEGER NOT NULL CHECK (number_of_reviews >= 0),
  review_scores_rating   REAL    CHECK (review_scores_rating BETWEEN 0 AND 5),
  license                TEXT,
  last_scraped           TEXT    NOT NULL
) STRICT;

-- One row per listing per date.
CREATE TABLE calendar (
  listing_id     INTEGER NOT NULL REFERENCES listings(listing_id),
  date           TEXT    NOT NULL,
  available      TEXT    NOT NULL CHECK (available IN ('t','f')),
  minimum_nights INTEGER CHECK (minimum_nights >= 1),
  maximum_nights INTEGER CHECK (maximum_nights >= minimum_nights),
  PRIMARY KEY (listing_id, date)
) STRICT;

CREATE TABLE reviews (
  review_id     INTEGER PRIMARY KEY,
  listing_id    INTEGER NOT NULL REFERENCES listings(listing_id),
  date          TEXT    NOT NULL,
  reviewer_id   INTEGER NOT NULL,
  reviewer_name TEXT,
  comments      TEXT
) STRICT;
