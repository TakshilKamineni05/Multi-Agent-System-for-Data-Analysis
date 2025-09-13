from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# Agent contracts

@dataclass
class ColumnInfo:
    name: str
    inferred_type: str
    role: Optional[str] = None


@dataclass
class Profile:
    n_rows: int
    columns: List[ColumnInfo]
    candidate_time_col: Optional[str] = None
    numeric_cols: List[str] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)


@dataclass
class PlanItem:
    insight_id: str
    applicable: bool
    reason: Optional[str]
    bindings: Dict[str, str]
    instructions: str
    library_hints: List[str]
    metrics_expected: List[str]
    quality_gates: Dict[str, Any]


@dataclass
class EvalReport:
    stage: str
    passed: bool
    score: float
    issues: List[str] = field(default_factory=list)
    fix_hint: Optional[str] = None


@dataclass
class InsightResult:
    insight_id: str
    status: str  # success|failed|skipped
    metrics: Dict[str, Any]
    evidence: Dict[str, Any]
    notes: Optional[str] = None


# Helper

REQUIRED_CONTRACT_KEYS = {
    "Profile": ["n_rows", "columns"],
    "PlanItem": ["insight_id", "applicable", "bindings", "instructions"],
    "EvalReport": ["stage", "passed", "score"],
    "InsightResult": ["insight_id", "status", "metrics", "evidence"],
}
