# ──────────────────────────────────────────────────────────────────────────────
# File: main.py
# Purpose: Minimal demo wiring Profiler → Planner (no CLI args)
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import os
import pickle
from datetime import datetime
from pathlib import Path
from typing import Any, Dict
import logging

from dotenv import load_dotenv
from openai import OpenAI

from src.agents.coder import Coder
from src.agents.planner import Planner
from src.agents.profiler import Profiler
from src.agents.reporter import Reporter
from src.insights import InsightList
from src.models import (AiArgs, DatasetRef, InsightSpec, PlannerInput, AnalysisOutput, CoderInput, CoderOutput,
                        ProfilerOutput, ReporterInput)
from src.tools.e2b import E2BSession

to_save = ['profile', 'plan', 'code', 'report']


def save_state(name: str, vars: Dict[str, Any]) -> None:
    with open(f"temp/{name}.pkl", "wb") as f:
        pickle.dump(vars, f)


def load_state(name: str):
    with open(f"temp/{name}.pkl", "rb") as f:
        return pickle.load(f)


def main() -> None:
    load_dotenv()
    csv_path = r"./data/pedestrian_data_tabulated.csv"
    run_dir = Path(f"./runs/{datetime.now().strftime('dev %Y-%m-%d %H.%M.%S')}/")
    ai = AiArgs(model="gpt-5-mini", openai=OpenAI())

    profiler = Profiler(ai=ai)
    e2b = E2BSession(run_dir)
    remote_path = e2b.upload_file(csv_path)
    profile = profiler.run(DatasetRef(csv_path=remote_path), {'e2b': e2b})
    e2b.close()
    print("=== PROFILE ===")
    print(profile.model_dump_json(indent=2))

    insights = [InsightList.trend, InsightList.outstanding_no1]

    results = []

    for i, insight in enumerate(insights):
        output = run_analysis(insight, i + 1, ai, csv_path, profile)
        results.append(output)

    reporter = Reporter(ai=ai)
    report = reporter.run(ReporterInput(reports=results, profile=profile))

    report_path = run_dir / "report.md"
    report_path.write_text(report.summary_md, encoding='utf-8')

    print("=== DONE ===")


def run_analysis(insight: InsightSpec, insight_no: int, ai: AiArgs, csv_path: str,
                 profile: ProfilerOutput) -> AnalysisOutput:
    run_dir = Path(f"./runs/{datetime.now().strftime('dev %Y-%m-%d %H.%M.%S')}/{insight_no}/")
    os.makedirs(run_dir, exist_ok=True)

    planner = Planner(ai=ai)
    coder = Coder(ai=ai)

    p_input = PlannerInput(insight=insight, profile=profile)

    plan = planner.run(p_input)

    print("\n=== PLAN ===")
    print(plan.model_dump_json(indent=2))

    save_state(f"before_coder{insight_no}", {'insight': insight, 'profile': profile, 'plan': plan})

    e2b = E2BSession(run_dir)
    remote_path = e2b.upload_file(csv_path)
    code: CoderOutput = coder.run(
        CoderInput(dataset=DatasetRef(csv_path=remote_path), insight=insight, profile=profile, plan=plan), {'e2b': e2b})
    e2b.close()

    save_state(f"after_coder{insight_no}", {'insight': insight, 'profile': profile, 'plan': plan, 'code': code})

    results = load_state("after_coder")
    insight = results["insight"]
    profile = results["profile"]
    plan = results["plan"]
    code = results["code"]

    print("=== CODE ===")
    print(code.model_dump_json(indent=2))

    return AnalysisOutput(insight=insight, plan=plan, analysis=code)


if __name__ == "__main__":
    main()
