Target environment: E2B Data Analysis sandbox. The dataset is at {{dataset_remote_path}}.
Tasks: implement {{instructions}} for bindings {{bindings_json}}.
Use libraries first from: {{library_hints}}. Do not re-implement statistical tests or regressions.
Handle NA/dtypes; enforce time sorting for time-series; compute exactly: {{metrics_expected}}.
Output:

1. A Python dict result with keys metrics, evidence, notes.
2. Create any figures requested and call plt.show() so artifacts are captured; also save to /home/user/plots/.

If imports fail, attempt a single pip install using the E2B tool. Keep packages mainstream (pandas/scipy/statsmodels/sklearn/matplotlib).
