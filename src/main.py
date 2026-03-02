from __future__ import annotations

import os
import pickle
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
import logging

from collections import defaultdict
import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI

from src.agents.coder import Coder
from src.agents.planner import Planner
from src.agents.profiler import Profiler
from src.agents.reporter import Reporter
from src.insights import InsightList
from src.models import (
    AiArgs,
    DatasetRef,
    InsightSpec,
    PlannerInput,
    AnalysisOutput,
    CoderInput,
    CoderOutput,
    ProfilerOutput,
    ReporterInput,
)
from src.tools.e2b import E2BSession

to_save = ["profile", "plan", "code", "report"]


def save_state(name: str, vars: Dict[str, Any]) -> None:
    with open(f"temp/{name}.pkl", "wb") as f:
        pickle.dump(vars, f)


def load_state(name: str):
    with open(f"temp/{name}.pkl", "rb") as f:
        return pickle.load(f)


def _get_insight_by_title(title: str) -> InsightSpec:
    """
    Find an InsightSpec in InsightList.all whose .title matches `title` (case-insensitive).
    Raises KeyError if not found.
    """
    for spec in InsightList.all:
        if getattr(spec, "title", "").strip().lower() == title.strip().lower():
            return spec
    raise KeyError(f"No InsightSpec with title '{title}' found in InsightList.all")


def main() -> None:
    load_dotenv()
    ai = AiArgs(model="gpt-5-mini", openai=OpenAI())

    # --- 1) Load the spreadsheet of target insights (export your Excel to CSV) ---
    targets_path = Path("./data/insight_targets.csv")
    if not targets_path.exists():
        raise FileNotFoundError(
            f"Insight targets CSV not found at {targets_path}. "
            "Export your Excel to CSV with columns: Dataset, Insight"
        )
    df = pd.read_csv(targets_path)

    # --- 2) Map dataset names in the sheet -> actual local CSV paths (adjust as needed) ---
    dataset_paths: Dict[str, str] = {
        "pedestrian data": "./data/pedestrian-data.csv",
        "electricity price data": "./data/electricity-price-data.csv",
        "climate sensors data": "./data/microclimate-sensors-data.csv",
    }

    # --- 3) Build run list: insights per dataset ---
    wanted: Dict[str, List[InsightSpec]] = defaultdict(list)
    skipped_rows: List[str] = []
    for idx, row in df.iterrows():
        try:
            ds_name = str(row["Dataset"]).strip()
            insight_title = str(row["Insight"]).strip()
        except KeyError:
            raise KeyError(
                "CSV must contain columns: 'Dataset' and 'Insight' (case sensitive)."
            )

        if ds_name not in dataset_paths:
            skipped_rows.append(
                f"Unknown dataset '{ds_name}' in CSV (row {idx + 2}). "
                f"Known: {list(dataset_paths.keys())}"
            )
            continue

        try:
            spec = _get_insight_by_title(insight_title)
            wanted[ds_name].append(spec)
        except KeyError as e:
            skipped_rows.append(f"{e} (row {idx + 2})")

    # --- 4) Run per dataset: profile once, then run each requested insight ---
    run_root = Path(f"./runs/{datetime.now().strftime('dev %Y-%m-%d %H.%M.%S')}/")
    os.makedirs(run_root, exist_ok=True)

    all_results: List[AnalysisOutput] = []
    report_profile: ProfilerOutput | None = None  # keep one profile to pass to Reporter

    for ds_name, insight_specs in wanted.items():
        print(f"\n=== DATASET: {ds_name} ===")
        local_csv_path = dataset_paths[ds_name]

        # (a) Profile the dataset
        e2b_prof = E2BSession(run_root / ds_name / "_profile")
        remote_path = e2b_prof.upload_file(local_csv_path)
        profiler = Profiler(ai=ai)
        profile = profiler.run(DatasetRef(csv_path=remote_path), {"e2b": e2b_prof})
        e2b_prof.close()

        print("=== PROFILE ===")
        print(profile.model_dump_json(indent=2))

        # keep the first profile as the summary context for Reporter (if Reporter requires one)
        if report_profile is None:
            report_profile = profile

        # (b) Execute each requested insight for this dataset
        for idx, spec in enumerate(insight_specs, start=1):
            try:
                out = run_analysis(
                    insight=spec,
                    insight_no=idx,  # index within this dataset
                    ai=ai,
                    csv_path=local_csv_path,  # run_analysis will upload again inside its run_dir
                    profile=profile,
                    super_run_dir=run_root / ds_name,
                )
                all_results.append(out)
            except Exception as ex:
                print(
                    f"Failed to run analysis for '{spec.title}' on {ds_name}: {ex}"
                )

    # --- 5) Summarize everything in one report ---
    reporter = Reporter(ai=ai)
    # If your Reporter requires a profile, we pass the first dataset's profile
    report_input = ReporterInput(reports=all_results, profile=report_profile)
    report = reporter.run(report_input)

    report_path = run_root / "report.md"
    report_path.write_text(report.summary_md, encoding="utf-8")

    print("\n=== REPORT DONE ===")
    print(f"Saved to {report_path}")

    # --- 6) Log any skipped rows for quick fixes ---
    if skipped_rows:
        print("\n=== SKIPPED ===")
        for msg in skipped_rows:
            print(" -", msg)

    print("=== DONE ===")


def run_analysis(
    insight: InsightSpec,
    insight_no: int,
    ai: AiArgs,
    csv_path: str,
    profile: ProfilerOutput,
    super_run_dir: Path,
) -> AnalysisOutput:
    run_dir = super_run_dir / f"{insight_no}"
    os.makedirs(run_dir, exist_ok=True)

    planner = Planner(ai=ai)
    coder = Coder(ai=ai)

    p_input = PlannerInput(insight=insight, profile=profile)
    plan = planner.run(p_input)

    print("\n=== PLAN ===")
    print(plan.model_dump_json(indent=2))

    save_state(
        f"before_coder{insight_no}",
        {"insight": insight, "profile": profile, "plan": plan},
    )

    e2b = E2BSession(run_dir)
    remote_path = e2b.upload_file(csv_path)
    code: CoderOutput = coder.run(
        CoderInput(
            dataset=DatasetRef(csv_path=remote_path),
            insight=insight,
            profile=profile,
            plan=plan,
        ),
        {"e2b": e2b},
    )
    e2b.close()

    save_state(
        f"after_coder{insight_no}",
        {"insight": insight, "profile": profile, "plan": plan, "code": code},
    )

    print("=== CODE ===")
    print(code.model_dump_json(indent=2))

    return AnalysisOutput(insight=insight, plan=plan, analysis=code)


if __name__ == "__main__":
    main()
