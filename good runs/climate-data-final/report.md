Executive summary

This report summarizes automated analyses run against the microclimate sensor CSV (483,336 rows). Key results: (1) one extremely large PM2.5 aggregator value was identified from device ICTMicroclimate-10 but was marked suspicious because it exceeds the sensor metadata maximum; (2) many PM2.5 zeros (~13.4% of non-missing) make "lowest-value" alarms uninformative and no single-device minimal anomaly was flagged; (3) PM2.5 attribution is dominated by ICTMicroclimate-10 (≈61.9% of total PM2.5); (4) the outlier pipeline found no robust time-series outliers under conservative defaults but recorded duplicate timestamps and sampling metadata; (5) an aggregate trend test shows a large early→late median drop in PM2.5 but does not meet conservative criteria for a sustained monotonic trend; (6) automated seasonality and per-device "evenness" analyses produced no confident detections (and the evenness routine was not executed here). Detailed numbers, fit diagnostics and produced artifacts are listed below.

Outstanding No. 1 — single extreme leader (PM25)

Short statement
- A single device (ICTMicroclimate-10) produced a much larger PM2.5 aggregator (95th‑pct by device) than all others, but the value is implausibly large relative to sensor metadata and was flagged as "suspicious — manual inspection required" rather than auto-flagged.

Key numbers & diagnostics
- Measure: PM25 (95th percentile per Device_id)
- Leading device: ICTMicroclimate-10
- x_max (device 95th pct): 1014.400 µg/m³
- timestamp_of_max (device max row): 2024-09-15 09:43:48+00:00
- sample_count (top group): 11
- Baseline model: log–log linear fit on the remaining device-aggregates
  - model R² ≈ 0.8656 (strong fit)
  - predicted expected_top ≈ 29.02 µg/m³ (extrapolated to rank=1)
- Comparison metrics: ratio = x_max / expected_top ≈ 34.96; absolute_excess ≈ 985.38 µg/m³
- Decision: primary thresholds (ratio ≥ 2.5 and excess ≥ 3*MAD) are passed, but x_max > dataset PM25 metadata max (500 µg/m³) by >10% and x_max/median(rest) > 100 → marked suspicious for unit/data error and NOT auto-flagged as Outstanding No.1.

Artifacts
- /home/user/outstanding_no1_ranked_values.csv
- /home/user/outstanding_no1_summary.json
- /home/user/outstanding_no1_report.txt
- /home/user/plots/outstanding_no1_diagnostic_plot.png

Outstanding Last — unusually low leader (PM25 minima)

Short statement
- The smallest PM2.5 value is 0.0 and occurs very frequently across the fleet; parametric/bootstrap checks show 0.0 is below the modeled expected minimum, but zeros are common (~13.4% of non-missing) so this is likely a reporting/quality-state effect rather than a single-device anomalous minimum.

Key numbers & diagnostics
- Measure: PM25 (all non-missing values)
- Non-missing PM25 count: 461,232 (missing ≈ 4.57% overall)
- x_min: 0.0 — occurrences: 61,732 (≈13.38% of non-missing)
- Median (positive values): 3.0 µg/m³
- Parametric expected minimum (lognormal fit to positive values, sample N = 461,232): expected_min ≈ 0.01321 (σ_of_fit ≈ 0.00373)
- Bootstrap results: bootstrap_p (fraction of simulated minima ≤ 0.0) = 0.0 (no bootstrap minima reached 0 because zeros were excluded from values_except_min)
- Decision: parametric/bootstrap tests would formally trigger “extremely low” criteria, but because zeros are common and spread across devices and often coincide with PM10 zeros, the final decision was NOT to report an Outstanding Last (treat as low-information / artefact-prone).

Artifacts
- /home/user/outstanding_last_report.json
- /home/user/summary_stats.csv
- /home/user/plots/distribution_with_min_highlight.png
- /home/user/plots/boxplot_rest_vs_min.png
- /home/user/plots/time_series_device_ICTMicroclimate-09_around_min.png

Attribution — single source dominates total (PM25)

Short statement
- Summed PM2.5 across devices is heavily dominated by ICTMicroclimate-10, which accounts for a majority share and therefore meets the Attribution criterion.

Key numbers & diagnostics
- Aggregation: sum(PM25) per Device_id (no time window)
- Total summed PM25 (after dropping one NaN group): 7,890,309.0
- Leader: ICTMicroclimate-10
  - leader_value (summed PM25): 4,881,930.0
  - leader_share: ≈ 0.6187 (≈61.87% of total)
- Second place: ICTMicroclimate-11 — second_share ≈ 0.07998 (≈7.998%)
- Groups considered after cleaning: 11 (one group dropped due to NaN aggregated PM25)
- Classification: Attribution (leader_share ≥ 0.5)

Artifacts
- attribution_report.json
- attribution_leader_table.csv
- /home/user/plots/attribution_bar_chart.png
- attribution_text_summary.txt

Outstanding Top 2 — paired leaders

Short statement
- The planned Outstanding Top 2 analysis (detecting two jointly exceptional leaders per time window) was not executed in this environment; no per-window artifacts were produced.

Key notes
- The analysis plan and a runnable script were prepared but execution was not performed here; therefore no flagged windows or CSV/plots were generated in this report.

Artifacts
- (no artifacts produced for Outstanding Top 2 in this run)

Evenness — low within-group variability

Short statement
- The Evenness analysis (per-device low-dispersion detection across multiple measures) was not executed end-to-end in this environment; no summary artifacts were produced.

Key notes
- A complete script and plan were prepared, but full execution timed out / was not run here, so no device-level evenness CSV/plots are available in this report.

Artifacts
- (no artifacts produced for Evenness in this run)

Outlier — single-point/time-series outliers (PM25)

Short statement
- A time-series outlier pipeline ran for PM25 with conservative thresholds (MAD multiplier 4; neighbor isolation checks). Under those defaults, no isolated outliers were reported. The run produced data-quality artifacts (duplicates & sampling metadata) that are included.

Key numbers & diagnostics
- Target: PM25; parameters: rolling_window_hours = 1 (adjusted per-device to ≥3× median sampling interval), mad_multiplier = 4, neighbor_radius = 1, min_points_for_device = 50
- Duplicates detected: 1,271 duplicate (Device_id, Time) groups (same Device_id & Time repeated)
- Typical per-device median sampling interval: ≈ 900–902 seconds (~15 minutes)
- Candidate outliers: none survived the neighbor/isolation and artifact-exclusion rules under the conservative thresholds
- Files produced for review: duplicates and sampling metadata; no outlier CSV or plots were created because no flags were found

Artifacts
- /home/user/duplicates_report.csv
- /home/user/sampling_metadata.csv
- /home/user/outlier_quality_checks.txt
- /home/user/outlier_method_documentation.md

Trend — overall direction in PM25 time series

Short statement
- Aggregated daily-median PM25 shows a statistically significant difference between early and late deciles (drop from 4.5 → 1.0 µg/m³; Mann–Whitney p ≈ 1.78×10⁻¹⁰), but the robust global slope and sliding-window consistency do not meet conservative criteria for a sustained monotonic trend; classification: no clear trend.

Key numbers & diagnostics
- Data span used: full file → resampled to daily median (507 daily medians)
- OLS fit (PM25_median ~ days): slope ≈ −0.003552 µg/m³ per day, OLS p-value ≈ 0.050812, R² ≈ 0.00753
- Robust slope (Theil–Sen / Huber style): ≈ 0.0 µg/m³ per day (effectively zero)
- Early vs late medians (first vs last decile): early_median = 4.5 µg/m³, late_median = 1.0 µg/m³ → change ≈ −77.8% (absolute −3.5 µg/m³), Mann–Whitney p ≈ 1.78×10⁻¹⁰
- Sliding-window slope consistency: percent_same_sign ≈ 0% (local windows do not consistently share the overall sign), so direction is not stable across the series
- Classification: no clear trend (conservative rule requires consistent sign, robust slope ≠ 0, OLS p < 0.05)

Artifacts
- /home/user/plots/trend_pm25_over_time.png
- /home/user/plots/trend_pm25_scatter_with_fit.png
- /home/user/plots/trend_pm25_sliding_windows.png
- /home/user/trend_pm25_per_device.csv
- /home/user/trend_pm25_summary.json
- /home/user/trend_pm25_summary.txt

Seasonality — repeating cycles

Short statement
- Seasonality detection was applied across candidate periods (12 h, 1 d, 7 d, 30 d, 365 d) per device and variable. Under conservative detection thresholds (autocorr ≥ 0.4, seasonal_strength ≥ 0.5, permutation p ≤ 0.05, ≥3 cycles), no confident seasonality detections were produced and no multi-device consistent period (≥3 devices) was found.

Key numbers & diagnostics
- Candidate periods tested: 12 h, 1 d, 7 d, 30 d, 365 d (converted to lag steps per resample frequency)
- Detection thresholds: autocorrelation_at_lag ≥ 0.4; seasonal_strength ≥ 0.5; permutation p-value ≤ 0.05; ≥ 3 cycles
- Result: zero (Device_id, column, period) combinations passed all criteria

Artifacts
- (no seasonality detection artifacts produced — seasonality_report.csv is empty in this run)

Methods & data

Dataset summary (from provided profile)
- File: microclimate sensor CSV (profile supplied with this run)
- Rows: 483,336
- Key columns used in analyses: Device_id (12 distinct), Time (distinct 479,993; range 2024-01-01 → 2025-08-18 with timezone offsets), SensorLocation (11 distinct; missing ≈ 1.27%), LatLong (12; missing ≈ 2.38%), PM25 (continuous; distinct 545; missing ≈ 4.57%), PM10 (missing ≈ 4.57%), Noise (missing ≈ 4.57%), wind measures (Minimum/Maximum wind direction and some speed fields have ~10% missing), AirTemperature, RelativeHumidity, AtmosphericPressure
- Notable metadata ranges: PM25 profile min=0, max=500 µg/m³ (used for plausibility checks)

Processing notes
- Time parsing: ISO‑8601 strings with offsets were parsed to timezone-aware datetimes and normalized (UTC) where needed for resampling/rolling windows.
- Aggregations: per-device 95th percentile used for the Outstanding No.1 check; sums per device for Attribution; daily medians for global Trend.
- Robust methods: log–log regression for long-tail baseline (Outstanding No.1), MAD and bootstrap for spread/uncertainty, centered time-based rolling median/MAD for outlier detection, LOWESS/rolling medians for trend smoothing, permutation/circular-shift surrogates for seasonality p-values.

Limitations

- Missingness and zeros: Several columns have non-trivial missingness (wind fields ≈10% missing; PM/Noise ≈4.57% missing). PM25 contains many zero readings (≈13.38% of non-missing), which confounds minimal-value anomaly detection and requires censor-aware treatment. Where zeros are frequent, parametric tests on minima are low-information.
- Implausible values: One very large PM25 aggregator (1014.4 µg/m³) exceeds the dataset’s PM25 metadata maximum (500 µg/m³) — treated as suspicious for units/scale error and not auto-flagged.
- Analyses not executed or incomplete: Outstanding Top 2 and Evenness analyses were not executed end-to-end in this environment; scripts/plans were prepared but no artifacts were produced for them here.
- Conservative thresholds: Several routines used conservative defaults (e.g., MAD multiplier=4, combined_fraction thresholds, seasonal detection thresholds). These reduce false positives but may miss moderate/short events.
- Timezone and resampling assumptions: Time parsing respected offsets, but resampling choices (daily/6‑hour/hour) and window-sizing rules affect sensitivity. Results depend on those choices and on per-device sampling cadence.

All artifact file paths referenced in this report are attached below.