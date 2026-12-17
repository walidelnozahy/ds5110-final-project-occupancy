# 5. Performance on New Data (September 2026)

We locked the improved linear regression model on the June 15, 2026 snapshot and evaluated it once on the September 19, 2026 snapshot (commit `f32f6cc034732c353ba5fb138a28139cdd26af93`). During schema loading, 39 September listings with blank `minimum_nights` were rejected, leaving 4,329 listings overall (444 always unavailable and 3,885 active listings with at least one open night).

The neighbourhood finding held. Among the 3,885 active September listings, average calendar unavailability was 34.7% (95% host-resampled interval 32.2% to 37.5%), closely matching June's 35.7% (32.8% to 38.6%). Across the neighbourhoods with at least 30 listings, Beacon Hill remained highest at 45.7% (32.3% to 52.7%, 209 listings) and Chinatown remained lowest at 20.0% (8.0% to 33.0%, 45 listings).

On September, the locked model achieved R² = 0.087 and MAE = 0.228. That is higher than June's unseen-host cross-validation score (R² = −0.011 ± 0.034, MAE = 0.242 ± 0.007) and close to June's random-split score (R² = 0.096, MAE = 0.228), because many of the same hosts appear in both snapshots and the model recognizes host-level blocking habits already seen in June.
