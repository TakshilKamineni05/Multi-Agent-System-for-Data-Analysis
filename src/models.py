# ──────────────────────────────────────────────────────────────────────────────
# File: src/schemas/models.py
# Purpose: Shared Pydantic models used with OpenAI Structured Outputs
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Dict, Any

from openai import OpenAI
from pydantic import BaseModel, Field


class DatasetRef(BaseModel):
    csv_path: str = Field(..., description="Path to the CSV file")


class InsightSpec(BaseModel):
    id: str
    title: str
    category: str
    short_description: str
    instructions: List[str] = Field(..., description="Natural language instructions for the AI to accomplish")


def newInsight(id, title, category, short_description, instructions):
    return InsightSpec(
        id=id,
        title=title,
        category=category,
        short_description=short_description,
        instructions=instructions,
    )


class ColumnSchema(BaseModel):
    name: str
    dtype: str
    distinct_count: Optional[int] = None
    missing_pct: Optional[float] = None
    example_values: Optional[List[str]] = None


class ProfilerOutput(BaseModel):
    columns: List[ColumnSchema]
    row_count: int
    dataset_detailed_description: str
    warnings: List[str] = []
    artifacts: List[str] = []


class PlanStep(BaseModel):
    description: str = Field(..., description="A short, plain-English explanation of the step")
    reasoning: str = Field(...,
                           description="A short explanation why this step was performed and how it helps reach the goal")


class PlannerInput(BaseModel):
    insight: InsightSpec
    profile: ProfilerOutput


class PlannerOutput(BaseModel):
    plan: List[PlanStep] = Field(..., description="A deterministic, minimal sequence of steps to execute")
    assumptions: List[str] = Field(default_factory=list,
                                   description="Assumptions about data semantics and preprocessing", )
    data_checks: List[str] = Field(default_factory=list,
                                   description="Concrete preconditions to verify before running the plan", )


class AnalysisOutput(BaseModel):
    insight: InsightSpec
    plan: PlannerOutput
    analysis: CoderOutput


class ReporterInput(BaseModel):
    profile: ProfilerOutput
    reports: list[AnalysisOutput]


class ReporterOutput(BaseModel):
    summary_md: str = Field(..., description="Markdown report body")
    attachments: List[str] = Field(
        default_factory=list, description="All artifact paths referenced in the report"
    )


class ExecutionLog(BaseModel):
    code: str
    stdout: str
    stderr: str
    artifacts: List[str] = Field(default_factory=list)


class CoderInput(BaseModel):
    dataset: DatasetRef
    insight: InsightSpec
    profile: ProfilerOutput
    plan: PlannerOutput


class CoderResponse(BaseModel):
    success: bool
    result_str: str = Field(..., description="The result of the analysis in a short paragraph")
    result_json: str = Field(..., description="A full description of the analysis' results and findings")


class CoderOutput(BaseModel):
    success: bool
    artifacts: List[str]
    short_result: str
    results: Dict
    logs: List[str] = Field(default_factory=list)


@dataclass
class AiArgs:
    model: str
    openai: OpenAI
