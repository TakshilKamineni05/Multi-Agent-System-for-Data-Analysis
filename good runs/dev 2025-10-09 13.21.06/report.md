# Executive Summary
The outlier detection analysis processed 484,437 hourly observations from 73 sensors and identified 3,960 outlier rows across 50 sensors. All 73 sensors met the minimum-data requirement (>=72 hours) and were analyzed. Results, diagnostics and visualizations were saved to CSV and PNG artifacts (listed below) for review; the top affected sensor is Southern Cross Station with 411 flagged rows.

---

## Insight: Outlier detection summary
Short statement
- Robust, per-sensor detection identified isolated spikes, short multi-hour spikes, level shifts and instrument/data issues (long zero runs and repeated spikes). Outliers were detected using combined global and local MAD-based thresholds and neighbor-consistency checks.

Key numbers
- Rows processed: 484,437
- Sensors in dataset: 73
- Sensors analyzed (>=72 points): 73
- Total outlier rows flagged: 3,960
- Unique sensors with ≥1 outlier: 50
- Top sensor by number of outliers: Southern Cross Station — 411 outlier rows

Top 10 sensors by number of detected outliers (count of outlier rows)
1. Southern Cross Station — 411
2. QVM-Therry St (South) — 363
3. Westwood Place — 309
4. Bourke St Bridge — 279
5. Bourke Street Mall (South) — 276
6. Grattan St-Swanston St (West) — 251
7. Royal Pde - Grattan St — 234
8. Bourke Street Mall (North) — 232
9. Monash Rd-Swanston St (West) — 155
10. New Quay — 126

Relevant output artifacts (files)
- outlier_details.csv — detailed list of flagged rows (orig_index, Sensor_Name, timestamp, Hourly_Counts, outlier_type, reason, window_length_if_multi_point)
- outlier_summary.csv — one-line per sensor summary (total_points, num_outliers and breakdown by type)
- data_issues_log.csv — logged invalid rows, duplicate-collapses, long zero runs and other data issues
- detection_parameters.json — parameters used for detection (rolling windows, MAD multipliers, min_points)
- README_outlier_detection.txt — short README describing outputs and parameters
- Plots: per-sensor PNGs with outliers highlighted (see attachments for file names)

---

## Methods & Data
Dataset summary
- Rows: 484,437
- Columns used: Year, Month, Day, Hour, Weekday, Sensor_Name, Hourly_Counts
- Distinct sensors: 73
- Hourly_Counts: integer counts, range 0–1999
- Year column: single distinct value (2022) — dataset covers hours within that year only

Key processing steps and parameters (concise)
- Constructed timestamp from Year/Month/Day/Hour and preserved original dataframe index as orig_index.
- Coerced Hourly_Counts to numeric; invalid rows (if any) were logged and excluded.
- Collapsed duplicate (Sensor_Name, timestamp) groups using median(Hourly_Counts); duplicates recorded in data_issues_log.csv.
- Minimum series length required: 72 rows per sensor (all sensors met this threshold).
- Robust estimators: per-sensor global median and global MAD; rolling median and rolling MAD with windows of 24 and 168 hours (centered, min_periods=1).
- Thresholds used:
  - global threshold: global_median ± 6 × global_MAD
  - local thresholds: rolling_median ± 3 × rolling_MAD (for both 24h and 168h windows)
- A point was flagged only if it exceeded both local thresholds (24h and 168h) and the global threshold to reduce false positives.
- Neighbor checks classified contiguous candidate runs as: single_hour_spike (length=1), short_multi_hour_spike (length 2–3), level_shift (length ≥4). Long zero runs (≥24 hours) and repeated identical spikes were logged separately and not counted as standard outliers.

Files produced (primary)
- outlier_details.csv
- outlier_summary.csv
- data_issues_log.csv
- detection_parameters.json
- README_outlier_detection.txt
- Per-sensor plot PNGs (for sensors with outliers) in the plots directory

Caveats in the data
- Year is constant (2022), so results reflect a single-year sample; cross-year seasonality was not considered.
- Timestamps assumed to be regular hourly local time; no DST adjustments applied.

---

## Limitations
- Sampling and temporal assumptions: The rolling-window approach assumes relatively regular hourly sampling. Frequent missing hours or irregular gaps (not recorded as missing) can affect rolling medians/MADs and therefore detection sensitivity.
- Threshold choices: MAD multipliers (local=3, global=6) are conservative defaults. Different multipliers will change sensitivity — these are documented in detection_parameters.json but were not exhaustively tuned for this dataset.
- Long zero runs and repeated identical values: These are treated as data issues (long_zero_run, repeated_spike) and not flagged as individual outliers; if such patterns are meaningful events rather than sensor errors, they may be under-reported as anomalies.
- Aggregation of duplicates: Duplicate (Sensor_Name, timestamp) rows were collapsed by median; this preserves a central value but loses the original multiplicity and separate orig_index entries are joined (orig_index recorded as combined entries in data_issues_log.csv).
- Single-year coverage: With Year fixed to 2022, there is limited ability to detect cross-year regime changes or multi-year trends.
- Possible remaining false positives/negatives: Though neighbor checks reduce isolated false positives, unusual legitimate events (e.g., short real crowd surges) may be flagged; conversely small but systematic anomalies may be missed by conservative thresholds.

---

Artifacts (see attachments for file paths)
- Primary CSVs: outlier_details.csv, outlier_summary.csv, data_issues_log.csv, detection_parameters.json, README_outlier_detection.txt
- Plots: per-sensor PNGs for sensors with outliers (many are listed in attachments; top sensors’ PNGs included)

