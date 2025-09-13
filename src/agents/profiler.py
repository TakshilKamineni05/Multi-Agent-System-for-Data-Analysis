from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from src.core.schemas import ColumnInfo, Profile


INFER_NUMERIC = {"int64", "float64", "int32", "float32"}


def infer_type(series: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    return "string"


def infer_role(name: str, inferred_type: str) -> str | None:
    n = name.lower()
    if inferred_type == "datetime" or any(k in n for k in ["date", "time", "timestamp"]):
        return "time"
    if inferred_type == "numeric":
        return "value"
    return None


def profile_csv(csv_path: Path | str) -> Profile:
    df = pd.read_csv(csv_path)
    n_rows = len(df)
    cols: List[ColumnInfo] = []
    numeric_cols: List[str] = []
    candidate_time: str | None = None
    for name in df.columns:
        s = df[name]
        itype = infer_type(s)
        role = infer_role(name, itype)
        cols.append(ColumnInfo(name=name, inferred_type=itype, role=role))
        if itype == "numeric":
            numeric_cols.append(name)
        if role == "time" and candidate_time is None:
            candidate_time = name
    issues: List[str] = []
    if n_rows < 1:
        issues.append("empty_dataset")
    return Profile(
        n_rows=n_rows,
        columns=cols,
        candidate_time_col=candidate_time,
        numeric_cols=numeric_cols,
        issues=issues,
    )


def main(csv_path: str) -> None:
    p = profile_csv(csv_path)
    print(json.dumps(asdict(p)))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    args = ap.parse_args()
    main(args.data)
