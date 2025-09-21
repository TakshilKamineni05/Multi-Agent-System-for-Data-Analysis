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
    instructions: str = Field(..., description="Natural language instructions for the AI to accomplish")
    acceptance_criteria: Dict[str, Any] = Field(default_factory=dict,
        description="Keys/thresholds the Evaluator will check")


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
    reasoning: str = Field(..., description="A short explanation why this step was performed and how it helps reach the goal")


class PlannerInput(BaseModel):
    insight: InsightSpec
    profile: ProfilerOutput


class PlannerOutput(BaseModel):
    plan: List[PlanStep] = Field(..., description="A deterministic, minimal sequence of steps to execute")
    assumptions: List[str] = Field(default_factory=list,
        description="Assumptions about data semantics and preprocessing", )
    data_checks: List[str] = Field(default_factory=list,
        description="Concrete preconditions to verify before running the plan", )


@dataclass
class AiArgs:
    model: str
    openai: OpenAI
