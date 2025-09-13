from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd
from langchain.chat_models import init_chat_model


@dataclass
class ProfileReport:
    dataset_path: str
    n_rows: int
    n_cols: int
    columns: List[str]
    dtypes: Dict[str, str]
    numeric_columns: List[str]
    datetime_columns: List[str]
    sample: List[Dict[str, Any]]
    notes: List[str]


class Profiler:
    """
    Inspects the provided dataset and returns a light-weight profile that downstream
    agents (Planner, Coder, Evaluator) can use to make decisions.
    """

    def __init__(self, dataset_path: str):
        self.dataset_path = dataset_path

    def run(self, n_sample: int = 5) -> ProfileReport:
        df = self._load_df()
        n_rows, n_cols = df.shape
        dtypes: Dict[str, str] = {c: str(t) for c, t in df.dtypes.items()}
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        dt_cols = [
            c
            for c in df.columns
            if pd.api.types.is_datetime64_any_dtype(df[c])
            or self._looks_datetime_like(df[c])
        ]
        sample = df.head(n_sample).to_dict(orient="records")

        notes: List[str] = []
        if not numeric_cols:
            notes.append("No numeric columns detected. Many insights may not be applicable.")
        if not dt_cols:
            notes.append("No obvious datetime column detected. Time-series insights may be limited.")

        # LLM-powered commentary
        try:
            llm = init_chat_model("openai:gpt-4.1-mini")
            sys = {
                "role": "system",
                "content": (
                    "You are a data profiling assistant. Given a dataset schema summary, "
                    "provide 2-4 short bullet notes about potential analysis opportunities "
                    "and risks (missing datetime/numeric, likely preprocessing). Keep concise."
                ),
            }
            usr = {
                "role": "user",
                "content": (
                    f"Dataset path: {self.dataset_path}\n"
                    f"Rows: {n_rows}, Cols: {n_cols}\n"
                    f"Columns: {list(df.columns)}\n"
                    f"DTypes: {dtypes}\n"
                    f"Numeric columns: {numeric_cols}\n"
                    f"Datetime-like columns: {dt_cols}"
                ),
            }
            msg = llm.invoke([sys, usr])
            text = str(getattr(msg, "content", "")).strip()
            if text:
                # Split by lines
                for line in text.splitlines():
                    line = line.strip("- •* ").strip()
                    if line:
                        notes.append(line)
        except Exception as _:
            # Best-effort only; ignore LLM failures
            pass

        return ProfileReport(
            dataset_path=self.dataset_path,
            n_rows=n_rows,
            n_cols=n_cols,
            columns=list(df.columns),
            dtypes=dtypes,
            numeric_columns=numeric_cols,
            datetime_columns=dt_cols,
            sample=sample,
            notes=notes,
        )

    def _load_df(self) -> pd.DataFrame:
        # For now we assume CSV. Could be extended later.
        return pd.read_csv(self.dataset_path)

    @staticmethod
    def _looks_datetime_like(series: pd.Series) -> bool:
        if series.dtype == object:
            try:
                with warnings.catch_warnings():
                    warnings.filterwarnings(
                        "ignore",
                        message="Could not infer format, so each element will be parsed individually, falling back to `dateutil`.",
                        category=UserWarning,
                    )
                    pd.to_datetime(series, errors="raise")
                return True
            except Exception:
                return False
        return False
