# ──────────────────────────────────────────────────────────────────────────────
# File: main.py
# Purpose: Minimal demo wiring Profiler → Planner (no CLI args)
# ──────────────────────────────────────────────────────────────────────────────
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from src.agents.coder import Coder, CoderOutput
# Agents
from src.agents.profiler import Profiler
from src.agents.planner import Planner
from src.agents.reporter import Reporter

# Schemas
from src.schemas.models import (
    AiArgs,  # dataclass: model:str, openai:OpenAI
    DatasetRef,
    InsightSpec,
    PlannerInput, ReporterInput,
)

# E2B integration (central tool)
from src.tools import e2b


def main() -> None:
    load_dotenv()
    csv_path = r"./data/pedestrian_data_tabulated.csv"
    run_dir = Path(f"./runs/{datetime.now().strftime('dev %Y-%m-%d %H.%M.%S')}/")
    ai = AiArgs(model="gpt-5-mini", openai=OpenAI())
    profiler = Profiler(ai=ai)
    planner = Planner(ai=ai)
    coder = Coder(ai=ai)
    reporter = Reporter(ai=ai)

    e2b.init(run_dir)
    remote_path = e2b.upload_file(csv_path)
    profile = profiler.run(DatasetRef(csv_path=remote_path))
    e2b.close()

    print("=== PROFILE ===")
    print(profile.model_dump_json(indent=2))

    insight = InsightSpec(
        id="max",
        title="Maximum",
        instructions="Find the single maximum count at any location",
        acceptance_criteria={"must_include": ["maximum"]},
    )

    p_input = PlannerInput(
        insight=insight,
        profile=profile,
    )

    plan = planner.run(p_input)

    print("\n=== PLAN ===")
    print(plan.model_dump_json(indent=2))

    e2b.init(run_dir)
    remote_path = e2b.upload_file(csv_path)
    code: CoderOutput = coder.run(
        DatasetRef(csv_path=remote_path),
        insight,
        profile,
        plan
    )
    e2b.close()

    print("=== CODE ===")
    print(code.model_dump_json(indent=2))

    report = reporter.run(ReporterInput(
        profile=profile,
        plan=plan,
        analysis=code,
    ))

    # Save report to markdown file
    report_path = run_dir / "report.md"
    report_path.write_text(report.summary_md)

    print("=== DONE ===")

if __name__ == "__main__":
    main()
