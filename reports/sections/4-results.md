# 4. Results

## Listing features do not predict unavailability for new hosts

Table 1 scores each model on the June build snapshot with five folds split by host, so no host's listings are in both the training and the test fold.

| Model (June, 5 folds split by host) | R² (mean ± sd over folds) | MAE |
|---|---|---|
| Guess the June average | {{build.scores.average.r2_mean:.3f}} ± {{build.scores.average.r2_sd:.3f}} | {{build.scores.average.mae_mean:.3f}} |
| Baseline linear regression | {{build.scores.baseline.r2_mean:.3f}} ± {{build.scores.baseline.r2_sd:.3f}} | {{build.scores.baseline.mae_mean:.3f}} |
| Improved linear regression (locked) | {{build.scores.improved.r2_mean:.3f}} ± {{build.scores.improved.r2_sd:.3f}} | {{build.scores.improved.mae_mean:.3f}} |
| Improved, without price (sensitivity check) | {{build.scores.improved_no_price.r2_mean:.3f}} ± {{build.scores.improved_no_price.r2_sd:.3f}} | {{build.scores.improved_no_price.mae_mean:.3f}} |
| Improved, random split ignoring hosts (comparison only) | {{build.scores.improved_random_split.r2_mean:.3f}} ± {{build.scores.improved_random_split.r2_sd:.3f}} | {{build.scores.improved_random_split.mae_mean:.3f}} |

Neither model beats guessing the average on hosts it has not seen. The improved model's R² is {{build.scores.improved.r2_mean:.3f}}, and its guesses miss the true share by {{build.scores.improved.mae_mean:.1%}} of a listing's nights on average, barely better than the {{build.scores.average.mae_mean:.1%}} of a constant guess. Adding host size, superhost status, licence status, reviews per month and the room type by guests interaction did not help. Dropping price changes little, so price, which is missing exactly when a listing has no open nights, is not what drives the score.

Figure 1 shows why. Each dot is one listing's error (actual minus predicted share) against its prediction, from a model that never saw that listing's host. Both models put nine in ten listings between about 20% and 53% unavailable, while the real shares run from 0% to 100%, so the errors are large on both sides. The sharp lower edge is listings that are almost always open but still predicted near the middle. The improved model's cloud has the same shape and even predicts a few shares below zero, which a straight line allows but a share cannot be.

![Out-of-fold prediction errors for the baseline (left) and improved (right) models, June 15, 2026, folds split by host.](reports/figures/residuals.png)

The same improved model reaches R² {{build.scores.improved_random_split.r2_mean:.3f}} when the folds ignore hosts. The gap is host leakage: one host's near-identical listings land on both sides of the split, and the model recognises the host rather than learning something general. Splitting by host is the honest test for a new listing, and by that test the listing features say almost nothing about how much of its calendar will be unavailable. Section 6 shows where the remaining errors fall. Because the model cannot carry the conclusion, our finding is descriptive and does not rest on it.

## Unavailability depends strongly on the neighbourhood

Among the {{build.finding.overall.listings:,}} June listings with at least one open night, the average listing is unavailable on {{build.finding.overall.mean:.1%}} of its calendar nights (95% interval {{build.finding.overall.low:.1%}} to {{build.finding.overall.high:.1%}}). Figure 2 compares the {{build.finding.neighbourhoods_compared}} neighbourhoods with at least 30 listings. It is highest in {{build.finding.top.neighbourhood}}, {{build.finding.top.mean:.1%}} ({{build.finding.top.low:.1%}} to {{build.finding.top.high:.1%}}, {{build.finding.top.listings}} listings), and lowest in {{build.finding.bottom.neighbourhood}}, {{build.finding.bottom.mean:.1%}} ({{build.finding.bottom.low:.1%}} to {{build.finding.bottom.high:.1%}}, {{build.finding.bottom.listings}} listings).

The two intervals do not overlap, but we picked these two ends out of {{build.finding.neighbourhoods_compared}}, so the real gap is probably a little smaller, and the neighbourhoods in the middle overlap too much to rank. The intervals resample hosts rather than single listings, because one host's listings move together: in {{build.finding.top.neighbourhood}} the largest host has {{build.finding.top_largest_host_share:.0%}} of the listings, which is why its interval is wide. Including the {{build.finding.always_unavailable}} listings that are unavailable every night raises the city-wide average to {{build.finding.with_always_unavailable.mean:.1%}}. All of these are upper limits on real bookings, since an unavailable night may be booked or blocked by the host.

![Mean share of nights unavailable per Boston neighbourhood with at least 30 listings, June 15, 2026, with 95% intervals that resample hosts.](docs/neighbourhood_unavailability.png)

## The month pattern is mostly distance from the scrape date

Figure 3 shows the share of nights unavailable by calendar month for both snapshots. By calendar month the two snapshots disagree, but lined up by how many days ahead of the scrape date a night is, the two curves follow the same shape: high in the first month, when most nights are already booked, lowest two to eight months ahead, and rising again towards a year ahead, when many hosts have not opened their calendars yet. Most of the month pattern is therefore distance ahead, not season, which is why seasons stay out of the model.

![Share of nights unavailable by calendar month (left) and by days from the scrape date (right), June and September 2026 snapshots, with 95% intervals that resample hosts.](reports/figures/seasons_by_month.png)
