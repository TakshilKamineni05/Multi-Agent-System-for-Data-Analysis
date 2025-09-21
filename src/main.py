# ──────────────────────────────────────────────────────────────────────────────
# File: main.py
# Purpose: Minimal demo wiring Profiler → Planner (no CLI args)
# ──────────────────────────────────────────────────────────────────────────────
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# Agents
from src.agents.profiler import Profiler
from src.agents.planner import Planner

# Schemas
from src.schemas.models import (
    AiArgs,           # dataclass: model:str, openai:OpenAI
    DatasetRef,
    InsightSpec,
    PlannerInput,
)

# E2B integration (central tool)
from src.tools import e2b


def main() -> None:
    load_dotenv()

    csv_path = r"./data/pedestrian_data_tabulated.csv"

    # 1) Initialize E2B session for this run (so e2b.run_python is ready)
    run_dir = Path(f"./runs/{datetime.now().strftime('dev %Y-%m-%d %H.%M.%S')}/")


    # 2) Construct shared AI args (no temperature per your spec)
    ai = AiArgs(model="gpt-5-mini", openai=OpenAI())

    # 3) Instantiate agents
    profiler = Profiler(ai=ai)
    planner = Planner(ai=ai)

    # 5) Run the Profiler (read-only, via e2b.run_python under the hood)
    e2b.init(run_dir)
    remote_path = e2b.upload_file(csv_path)
    profile = profiler.run(DatasetRef(csv_path=remote_path))
    e2b.close()

    # (Optional) peek at what the profiler found
    print("=== PROFILE ===")
    print(profile.model_dump_json(indent=2))

    # 6) Define an insight (no inputs — works from profile)
    insight = InsightSpec(
        id="max",
        title="Maximum",
        instructions="Find the single maximum count at any location",
        acceptance_criteria={"must_include": ["maximum"]},
    )

    # 7) Build Planner input and run
    p_input = PlannerInput(
        insight=insight,
        profile=profile,
    )

    plan = planner.run(p_input)

    print("\n=== PLAN ===")
    print(plan.model_dump_json(indent=2))



if __name__ == "__main__":
    main()
