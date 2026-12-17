# 6. Limits and Failure Modes

## Where the model fails

The model does little better than guessing the mean. Its out-of-fold root mean square error ({{failure.overall.rmse:.3f}}) equals the outcome's own spread (SD {{failure.overall.actual_sd:.3f}}); the mean absolute error is {{failure.overall.mae:.3f}}, a quarter of the 0–1 scale. Predictions are squeezed toward the middle (SD {{failure.overall.predicted_sd:.3f}}) and run from {{failure.overall.predicted_min:.2f}} to {{failure.overall.predicted_max:.2f}}, {{failure.overall.below_zero}} of them impossible (below zero).

![Mean out-of-fold residual (actual minus predicted) by group, with host-resampled 95% intervals. June 15, 2026.](reports/figures/residuals_by_group.png)

Of {{failure.overall.groups_compared}} groups compared, {{failure.overall.groups_interval_excludes_0}} have intervals excluding zero (about one expected by chance), both at the ends of the predictions. The lowest-predicted fifth has a mean residual of {{failure.predicted_fifth.q1.mean_residual:+.1%}} (95% interval {{failure.predicted_fifth.q1.mean_residual_low:+.1%}} to {{failure.predicted_fifth.q1.mean_residual_high:+.1%}}), guessed too low; the highest fifth {{failure.predicted_fifth.q5.mean_residual:+.1%}} ({{failure.predicted_fifth.q5.mean_residual_low:+.1%}} to {{failure.predicted_fifth.q5.mean_residual_high:+.1%}}), too high. The listings it calls least and most unavailable are less extreme than it says. Room types, host sizes and the 10 largest neighbourhoods show no clear bias: hotel rooms ({{failure.room_type.hotel_room.mean_residual:+.1%}}, {{failure.room_type.hotel_room.listings}} listings) and Beacon Hill ({{failure.neighbourhood.beacon_hill.mean_residual:+.1%}}) look off, but their intervals include zero. Room type and neighbourhood are model inputs, so small errors for their groups are partly expected.

**Why, as a hypothesis.** Only {{failure.variation.room_type:.1%}} of the variance lies between room types and {{failure.variation.neighbourhood:.1%}} between neighbourhoods. Far more sits with the host: for the {{failure.variation.host_others_listings:,}} listings whose host has others, the mean of those others alone gives R² = {{failure.variation.host_others_r2:.2f}}. How a host runs the calendar (blocking dates, opening them only months ahead) may drive the outcome. No column records it, and host-grouped folds rightly keep the host itself out of the model. We have not tested this.

## What we do not conclude

- **No causes.** Results are associations: Beacon Hill's high share does not show that location causes it.
- **Booked or blocked.** Every share mixes bookings with blocked dates, an upper limit on bookings.
- **Live listings only.** Paused or removed listings are missing; results describe listings live on the scrape date.
- **Seasons mixed with distance ahead.** The season plot cannot separate demand from lead time.
- **`reviews_per_month` partly measures bookings.** Guests review stays, so this input partly records the outcome's past, not a driver of it.
- **Chance only.** Intervals cover the sampling of hosts, not which listings were collected.
