from dotenv import load_dotenv
from openai import OpenAI
from src.agents.planner import Planner
from src.schemas.models import PlannerInput, DatasetRef, InsightSpec, ProfilerOutput, ColumnSchema, AiArgs

load_dotenv()

ai = AiArgs("gpt-5-mini", OpenAI())
planner = Planner(ai)

inp = PlannerInput(
    dataset=DatasetRef(csv_path="/data/sample.csv"),
    insight=InsightSpec(
        id="max",
        title="Maximum",
        instructions="Find the single maximum count at any location",
        acceptance_criteria={"must_include": ["maximum"]},
    ),
    profile=ProfilerOutput(
        columns=[ColumnSchema(name="date", dtype="datetime"), ColumnSchema(name="location", dtype="str")],
        row_count=1,
    ),
)

out = planner.run(inp)
print(out.model_dump_json(indent=2))


