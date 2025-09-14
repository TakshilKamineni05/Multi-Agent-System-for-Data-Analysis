from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import List

import pandas as pd

from src.core.schemas import ColumnInfo, Profile
from src.integrations.e2b import E2BSession


def profile_with_e2b_llm(session: E2BSession, dataset_remote_path: str, max_runtime_s: int = 60) -> Profile:
    """Use an LLM to generate profiling Python, run it in E2B, and parse a Profile.

    The generated code must:
    - Load the CSV from dataset_remote_path with pandas
    - Infer column types (numeric, datetime, boolean, string) and an optional role (time/value)
    - Identify candidate_time_col, numeric_cols, n_rows, and issues (empty_dataset if 0 rows)
    - Optionally create a quick plot and call plt.show() so E2B emits artifacts
    - Print a single JSON object on the last line with keys: {n_rows, columns[{name,inferred_type,role}], candidate_time_col, numeric_cols, issues}
    """
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    import json as _json

    sys_rules = (
        "You are an expert Python data analyst writing code for an E2B Data Analysis sandbox.\n"
        "Rules: Use pandas, avoid shell commands, handle NA/dtypes, and call plt.show() for any charts.\n"
        "Return ONLY executable Python code (no backticks).\n"
    )
    prompt = ChatPromptTemplate.from_messages([
        ("system", sys_rules),
        (
            "user",
            "Generate a concise Python 3.11 script that:\n"
            "- Imports json, pandas as pd, matplotlib.pyplot as plt.\n"
            f"- Loads the CSV from '{dataset_remote_path}'.\n"
            "- For each column, infer type in {numeric, datetime, boolean, string}.\n"
            "- Assign role 'time' if column is datetime or name hints (date/time/timestamp), else 'value' for numeric.\n"
            "- Compute: n_rows, candidate_time_col, numeric_cols list, issues (empty_dataset if n_rows==0).\n"
            "- Optionally show one quick plot (hist or line) and call plt.show().\n"
            "- Finally, print(json.dumps({\"n_rows\": n_rows, \"columns\": columns, \"candidate_time_col\": candidate_time_col, \"numeric_cols\": numeric_cols, \"issues\": issues})) as the ONLY last line of stdout.\n"
        ),
    ])
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    code = llm.invoke(prompt.format()).content
    rr = session.run_code(code, timeout=max_runtime_s)

    parsed = None
    for line in rr.stdout.splitlines():
        s = line.strip()
        if s.startswith("{") and s.endswith("}") and '"n_rows"' in s:
            try:
                parsed = _json.loads(s)
            except Exception:
                continue
    if parsed is None:
        raise RuntimeError("Profiler did not produce JSON output")

    cols: List[ColumnInfo] = []
    for c in parsed.get("columns", []) or []:
        cols.append(ColumnInfo(name=c.get("name"), inferred_type=c.get("inferred_type"), role=c.get("role")))
    return Profile(
        n_rows=int(parsed.get("n_rows", 0)),
        columns=cols,
        candidate_time_col=parsed.get("candidate_time_col"),
        numeric_cols=list(parsed.get("numeric_cols", []) or []),
        issues=list(parsed.get("issues", []) or []),
    )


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
