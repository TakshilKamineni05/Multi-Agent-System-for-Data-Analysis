Executive Summary

The single highest pedestrian count in the dataset is 9,509 at the Bourke St Bridge. This peak was observed on 2022-05-13 at 22:00 (row index 4014) and is reported in the produced JSON and a per-location maxima plot. The computation examined 74 sensor/location columns (73 had at least one numeric value) and handled mixed dtypes and missing values by coercing values to numeric and ignoring NaNs.

Insight: Maximum

- Statement: The global maximum pedestrian count observed across all sensors is 9,509.
- Key numbers and context:
  - maximum: 9509.0
  - location (column): Bourke St Bridge
  - Date_Time (parsed, ISO): 2022-05-13T22:00:00
  - Date_Time_original (original string in file for that row): "nan"
  - Year: 2022
  - Month: May
  - Mdate: 13
  - Day: Friday
  - Time (hour): 22
  - row_index: 4014
  - sensor columns examined: 74 (73 had non-NaN maxima)
  - tie-breaking: alphabetical column name then earliest Date_Time (not needed here; only one column reached the global max)
- Artifacts:
  - maximum_summary.json (/home/user/maximum_summary.json)
  - max_per_location_bar.png (/home/user/plots/max_per_location_bar.png)

Methods & Data

- Dataset size: 7,296 rows; 79 columns (calendar fields plus ~74 sensor/location count columns). The profiler described tabulated hourly pedestrian counts with Date_Time and calendar fields plus many location-specific count columns.
- Calendar columns used: Date_Time, Year, Month, Mdate, Day, Time.
- Sensor columns: all columns except the calendar fields (identified programmatically). 74 sensor/location columns were identified; 73 had at least one numeric (non-NaN) value after coercion.
- Parsing & coercion: Date_Time strings were parsed to timezone‑naive datetimes (no parse failures reported). All sensor/location columns were coerced to numeric with non-convertible entries turned to NaN; NaNs were left as missing (not imputed).
- Artifacts generated: maximum_summary.json (JSON with the maximum and contextual fields) and max_per_location_bar.png (bar chart of per-location maxima, highlighted global max).

Limitations

- Missing data: several sensor columns have very high missingness (>50% missing). Columns reported with >50% missingness include: Collins Place (North); Town Hall (West); Birrarung Marr; Elizabeth St-Lonsdale St (South); Elizabeth St-La Trobe St (East); Bourke St - Spencer St (South); Errol St (West). Missingness can reduce confidence in maxima for sparsely-populated sensors.
- Mixed dtypes and conversions: sensor columns contain a mix of integer and float representations and a small number of non-numeric values were coerced to NaN; this was handled but may affect sensors with many non-numeric entries.
- Source timestamp text anomaly: the parsed Date_Time for the selected maximum is valid (2022-05-13T22:00:00), but the original string recorded for that row is the literal "nan" in the source file; this indicates a missing or unusual original text value for that row even though parsing succeeded (keep this in mind when tracing back to raw data).
- Single-result tie-breaking: when multiple identical maxima occur, a deterministic tie-breaker (alphabetical column name then earliest Date_Time) was applied to return a single result; this policy affects reproducibility when true ties exist.

