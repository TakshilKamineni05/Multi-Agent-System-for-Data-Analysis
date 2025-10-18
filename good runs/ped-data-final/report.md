Executive summary

This report summarizes automated checks run on the pedestrian Hourly_Counts dataset (484,437 rows, 73 sensors). Key findings: (1) No sensor was identified as a single dominant outlier ("Outstanding No. 1"); (2) two sensors were flagged as clear "Outstanding Top 2" cases and four additional sensors showed a single extremely dominant top value; (3) no sensors met conservative "Evenness" criteria; and (4) the global Trend analysis produced a positive slope but narrowly failed the internal consistency threshold and is reported conservatively as "no clear trend." Several other analyses (Outstanding Last, Attribution, Outlier, Seasonality) were not executed in this session but complete, runnable scripts and artifacts were prepared.

Outstanding No. 1 — leading single value unusually high

Short statement
- Result: No sensors were flagged as Outstanding No. 1 under the conservative defaults.
Key numbers & configuration
- Groups analyzed: 73 sensors
- Flagged groups: 0
- Decision thresholds used: min_n = 8; bootstrap iterations B = 500; ratio_threshold = 3.0; p-value threshold = 0.01; residual multiplier k = 3.0; data_error_scale = 1000
- Rationale summary: For every sensor, either the bootstrap p-value was > 0.01 or the x_max / expected_median ratio < 3, or residual-based checks failed; in some sensors the baseline fit quality (low R^2) reduced confidence in extreme claims.
Artifacts
- outstanding_no1_report.csv (per-sensor diagnostics and model parameters)
- outstanding_summary.json (summary of flagged groups — empty)
- outstanding_no1_runlog.txt (parameters and seed)

Outstanding Last — smallest value unusually low

Short statement
- Result: Not executed in this session. A complete, ready-to-run analysis script was produced (bootstrap-based expected-min estimation, MAD-based z-scores, timestamp/context checks).
Key notes
- The provided script writes outstanding_last_flags.csv and plots when executed on the host dataset. It implements the planned checks (min_count = 5, z threshold = 3, pct_drop threshold = 25%).
Artifacts
- (script prepared; no run artifacts produced here)

Attribution — single value accounts for >= 50% of group total

Short statement
- Result: Not executed here; a ready-to-run script was prepared. (The execution environment used for some development produced a top-10 bar chart artifact available below.)
Key notes
- The planned aggregation is SUM(Hourly_Counts) by Sensor_Name with a 50% leader-share test and a near-zero grand-total check (1e-8). The script writes attribution_summary.json, attribution_table.csv, attribution_report.txt and a top-10 bar chart when run.
Artifacts
- runs\dev 2025-10-18 13.34.37\3\figs\attribution_bar_top10.png

Outstanding Top 2 — two largest values unusually large together

Short statement
- Result: Two sensors met conservative criteria for "Outstanding Top 2." Four additional sensors were classified as "Top1-only outlier" because the second-largest value failed the strict per-value thresholds.
Key numbers (per flagged sensor)
- Sandridge Bridge — Flag: Outstanding Top 2
  - n = 7,296; top1 = 2,239; top2 = 1,719
  - expected_top1 ≈ 1,096.40; expected_top2 ≈ 1,052.42
  - z1 ≈ 5.18 (p1 ≈ 1.1e-7); z2 ≈ 3.02 (p2 ≈ 0.0013)
  - pct_over_expected: top1 ≈ +104%; top2 ≈ +63%
  - dominance_ratio (top1+top2) / mean(rest) ≈ 13.8; permutation p_combined ≈ 0.0
- Swanston St - RMIT Building 14 — Flag: Outstanding Top 2
  - n = 5,785; top1 = 2,944; top2 = 2,795
  - expected_top1 ≈ 1,278.20; expected_top2 ≈ 1,224.13
  - z1 ≈ 6.24 (p1 ≈ 2.2e-10); z2 ≈ 5.88 (p2 ≈ 2.0e-9)
  - pct_over_expected: top1 ≈ +130%; top2 ≈ +128%
  - dominance_ratio ≈ 18.3; p_combined ≈ 0.0
- Top1-only outliers (examples): Webb Bridge; La Trobe St (North); Errol Street (East); Queensberry St - Errol St (South). Each had an extremely large top1 (z very large) but the second value did not pass the strict z/pct thresholds required for the two‑value label.
Method summary & thresholds
- Baseline: per-group rest statistics, log1p used when skew > 1; order-statistic approximation for expected top values; permutation test (default 1,000 samples) for combined-p evidence.
- Decision thresholds (defaults): z > 3, pct_over_expected > 50%, dominance_ratio > 2, p_combined < 0.01.
Artifacts (summary of files produced)
- /home/user/outstanding_top2_summary.csv
- /home/user/outstanding_top2_examples.csv
- /home/user/outstanding_top2_diagnostics.json
- /home/user/outstanding_top2_report.txt
- /home/user/outstanding_top2_metadata.json
- Plots for flagged sensors (saved under runs/dev.../4/figs): expected_vs_actual and top20 plots for flagged sensors (listed in attachments).

Evenness — values very similar across a group

Short statement
- Result: No sensors met the conservative Evenness criteria; all 73 sensors were classified as not_even under the configured thresholds.
Key numbers & configuration
- Dataset rows checked: 484,437; sensors: 73
- Evenness thresholds used (defaults): max/min ratio <= 1.1 OR relative_spread <= 0.10 and MAD/median <= 0.05 OR std/median <= 0.10 (special absolute rules used when median == 0). Minimum samples required = 5.
- Observations: many sensors have min == 0 which causes max/min ratio to be unhelpful; the relative measures (relative_spread, MAD/median) did not meet the tight thresholds for any sensor.
Artifacts
- /home/user/evenness_summary_by_Sensor_Name.csv
- /home/user/evenness_results.json
- /home/user/evenness_thresholds.json
- /home/user/summary_statements.txt
- /home/user/evenness_summary_overall.csv
- runs\dev 2025-10-18 13.34.37\5\figs\evenness_boxplot_overall.png

Outlier (time-series single-point anomalies)

Short statement
- Result: Not executed to completion in this session due to runtime constraints. A full outlier-detection pipeline script was implemented and made available; it performs per-sensor rolling-median/MAD local checks, neighbor validation, system-wide suppression heuristics, and writes outliers.csv and per-sensor plots when run.
Key notes
- Default parameters implemented: rolling window 25 hours, k_local = 6, k_global = 8, neighbor_k = 2, extreme = 5 * p99; duplicate aggregation and gap-filling included.
Artifacts
- (script prepared; no final outlier artifact produced here)

Trend — overall increasing/decreasing direction

Short statement
- Result: Global linear fit gives a positive slope (increase over time) and large early→late means increase, but sliding-window consistency falls just below the conservative consistency threshold, so final classification is "no clear trend" per the strict rule set.
Key numbers
- Global OLS slope ≈ +0.8755 counts/hour (slope SE ≈ 0.098; p ≪ 0.001)
- Spearman rho ≈ +0.0904 (p ≈ 1.06e-14)
- Early (first 10%) mean ≈ 16,442; Late (last 10%) mean ≈ 26,291 → absolute change ≈ +9,848 (+59.8%)
- Sliding-window consistency: 66.7% of windows matched global slope sign (threshold for classification set at 70%)
- Influence checks: removing top 1% points changed slope by ≈ 5.5% (robust to outliers); no single sensor contributed > 25% of total counts.
Artifacts
- runs\dev 2025-10-18 13.34.37\7\figs\trend_hourly_counts_over_time.png
- runs\dev 2025-10-18 13.34.37\7\figs\trend_outliers.png
- runs\dev 2025-10-18 13.34.37\7\figs\analysis_parameters.json
- runs\dev 2025-10-18 13.34.37\7\figs\artifacts.json

Seasonality — repeating cycles (daily/weekly/etc.)

Short statement
- Result: Not fully executed in this session due to compute/time limits. A full seasonality pipeline script was prepared (per-sensor resampling, 24/168/720-hour candidates, shift-correlation, mean-cycle variance explained, permutation p-values, spike/detrend robustness checks). Running the script on the host will produce seasonality_scores.csv and per-sensor cycle plots.
Artifacts
- (script prepared; no run artifacts produced here)

Methods & data

- Source & shape: dataset profile provided: 484,437 rows and columns Year (int), Month (int), Day (int), Weekday (string), Hour (0–23 int), Sensor_Name (73 unique strings), Hourly_Counts (integer counts, min=0, max=9999). Year in the profile contains a single value (2022); Month values run 1..10 in the sample.
- Grouping: default grouping used for single-point checks was Sensor_Name. Global analyses (Trend, aggregate seasonality) aggregated across sensors by timestamp.
- Modeling & diagnostics: per-plan methods were followed — order-statistic and power-law style baselines for top-value checks, log/log1p transforms where skew required, bootstrap (Outstanding No.1 used B=500 in reported run), permutation tests for combined-sum significance (Outstanding Top 2), robust statistics (median, MAD, IQR) and rolling-window baselines for time-series checks, plus diagnostics recorded (model intercept/slope/R^2, bootstrapped CIs, z-scores, p-values, residual std).
- Artifacts produced (selected): outstanding_no1_report.csv, outstanding_summary.json, outstanding_no1_runlog.txt, outstanding_top2_*.csv/.json/.txt and flagged plots (runs/dev.../4/figs/...), evenness summaries and plot, trend plots and parameter manifest, and an attribution bar chart (development run). See attachments list for filenames.

Limitations

- Incomplete executions: Several analyses (Outstanding Last, Attribution, Outlier full run, Seasonality full run) were not executed to completion in this session; for these I prepared ready-to-run scripts and documented outputs but no final CSV/plots were produced here.
- Conservative thresholds: Single-point detectors used conservative defaults (e.g., z>3, ratio≥3, p≤0.01). This minimizes false positives but can miss borderline candidates.
- Model fit sensitivity: Power-law / log-log fits and order-statistic approximations are sensitive to small sample sizes and degenerate variance. Where fits had low R^2 or sigma≈0 the pipeline used fallbacks (log-linear, median-based), and flagged such groups as inconclusive where appropriate.
- Zeros and sentinel values: Many sensors have zero counts (min=0). Ratios involving max/min can be infinite; the routines used MAD/median or percentile-based fallbacks, but zero-heavy groups reduce some tests' sensitivity. The dataset includes an upper sentinel-looking value (9999) which is treated as a potential cap/censoring value in Evenness and seasonality checks.
- Time & compute: Permutation/bootstrap components (B up to 1,000 and n_permutation_samples up to 1,000) are computationally intensive; the run used reduced bootstrap sizes in some routines (Outstanding No.1 used B=500). Exact p-value precision is limited by the chosen number of resamples.

Attachments

(See the attachments array returned alongside this report for all files referenced above.)
