# 3. Methods

**From raw files to model** (`make all`; the same steps per snapshot):

```
raw listings, calendar, reviews (per snapshot)
 -> load_db.py     schema; refused rows set aside  -> audit.db
 -> clean.py       sentinels, placeholders, HTML   -> clean.db
 -> features.py    unavailable share (SQL)         -> listings_model.parquet
 -> model.py       June: two models, the finding   -> predictions.csv
     -> failure_modes.py   residuals by group
     -> evaluate.py        locked model, once on September
seasons.py         both snapshots: share by month
```

**Outcome.** `unavailable_share` is the share of a listing's calendar nights marked unavailable. Unavailable means booked **or** blocked by the host, and the calendar cannot tell which, so it is an upper limit on bookings. Listings unavailable every night are left out: a fully closed calendar looks blocked, not booked. [`reports/finding.txt`](reports/finding.txt) states how much keeping them would raise the average.

**Models.** Two linear regressions. The baseline uses price, guests, bedrooms, rating, reviews, minimum nights, a no-maximum flag, description length, room type and neighbourhood (one-hot). The improved model adds reviews per month, superhost, licence status (none, exempt or registered), host size in three groups (1, 2–10 and 11+ listings, since one host has 227 listings and a raw count let that host pull the fit) and a room type × guests interaction for private and hotel rooms (the 3 shared rooms all take one guest). `instant_bookable` is blank in every row of both snapshots, so it is left out. The `availability_*` columns are excluded: they come from the outcome's calendar. Both are compared with guessing the training mean by R² and mean absolute error over five folds.

**Missing values** ([`reports/audit.md`](reports/audit.md), Missingness). Fills sit inside the pipeline, so they are learned from training folds only. A price-missing flag would hand the model a symptom of the outcome, so price gets none.

| Variable | Why missing | What we do |
|---|---|---|
| price | no open dates, so no quote (tied to the outcome) | median, **no** flag; refit without price |
| bedrooms | often blank for private rooms | median + flag |
| rating | no reviews yet | median + flag |
| minimum nights | one sentinel (400 nights) | median |
| description | none written | 0 words |

**Folds grouped by host.** A host's listings are often near-copies run the same way, so they move together. A random split puts a host's other listings in training, scoring the model partly on hosts it has seen. Grouping by host (`GroupKFold`, 5 folds, seed 5110) scores it on unseen hosts, as a new listing would be.

**Intervals.** Every 95% interval resamples hosts, the sampled unit (Week 9), 2,000 times. Groups under 30 listings get none, and we report how many groups were compared, since about one in twenty misses by chance.

**Season plot.** Each listing's unavailable share per calendar month, averaged over the finding's listings, with host-resampled intervals; both snapshots on one plot. Within a snapshot a later month is also further ahead, when fewer nights are booked or open, so month and distance are mixed; months both snapshots cover show the same nights from two distances.

**Failure analysis.** Out-of-fold residuals (actual minus predicted) by room type, host size, the 10 largest neighbourhoods and fifths of the prediction. Grouping by the actual share instead would make any imperfect model look biased at both ends (Week 11: residuals against fitted values).
