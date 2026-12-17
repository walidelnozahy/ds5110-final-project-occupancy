# Exploratory plots

Made by `python src/eda.py` from `data/derived/2026-06-15/listings_model.parquet`. Plot 01 uses all 4,378 listings (including the 341 unavailable every night); plots 07–11 use the same 4,037 listings as the model (`always_unavailable == 0`). These plots come before any summary of the finding. Don't edit this file by hand: rerun the script.

The Occupancy question also asks about seasons. This step does not plot them: in one snapshot, season and distance from the scrape date are mixed (`reports/audit.md`, limit 2). Seasonal EDA waits for the final.

## Unavailable share

![Unavailable share](01_unavailable_share.png)

Listings spread across the whole range, with 341 unavailable every night and 133 never unavailable, so the mean (40.7%) hides two piles at the ends.

## Price

![Price](02_price.png)

Of the 3,693 listings with a price (685 have none), half charge under $279 a night, and 153 above $1,000 stretch the scale to the right.

## Room type

![Room type](03_room_type.png)

Entire home/apt makes up 69% of listings, and Shared room has only 4.

## Neighbourhood

![Neighbourhood](04_neighbourhood.png)

Dorchester has the most listings (577) and 2 of the 25 neighbourhoods have fewer than 30, too few for a reliable average.

## Minimum nights

![Minimum nights](05_minimum_nights.png)

The most common minimum stays are 1 night (1,901 listings), 29 nights (849 listings) and 30 nights (496 listings), with a long tail up to 365.

## Number of reviews

![Number of reviews](06_number_of_reviews.png)

901 listings have no reviews and the median is 13, but a few have over 473, so the distribution is very skewed.

## Unavailable share against price

![Unavailable share against price](07_share_by_price.png)

The median unavailable share by price band is 28% at $0–100, 33% at $100–200, 27% at $200–300, 27% at $300–500, 30% at $500–1000, with no clear trend; listings with no price (344) are left out.

## Unavailable share by room type

![Unavailable share by room type](08_share_by_room_type.png)

Median unavailable share: Entire home/apt 29%, Private room 30%, Hotel room 5%, Shared room 8% (Shared room has only 3 listings, too few to compare).

## Unavailable share by neighbourhood

![Unavailable share by neighbourhood](09_share_by_neighbourhood.png)

By median, South Boston is highest (48%), but by average Beacon Hill is (50.4%). Chinatown is mostly open (median 3%), with a few heavily blocked listings raising the average to 18%.

## Unavailable share by minimum nights

![Unavailable share by minimum nights](10_share_by_minimum_nights.png)

Median unavailable share by minimum stay: 1 night 29%, 2–28 nights 35%, 29–30 nights 29%, 31+ nights 17% (1 listing with no minimum is left out).

## Unavailable share by number of reviews

![Unavailable share by number of reviews](11_share_by_number_of_reviews.png)

Median unavailable share by number of reviews: 0 reviews 18%, 1–9 26%, 10–49 29%, 50–99 32%, 100+ 38%.
