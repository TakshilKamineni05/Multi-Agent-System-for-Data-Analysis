from __future__ import annotations

from operator import add
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict, Annotated

from langgraph.graph import StateGraph, END
from langgraph.graph.message import Send

from src.integrations.e2b import E2BSession
from src.core.schemas import Profile, PlanItem, InsightResult, EvalReport
from src.agents.profiler import profile_with_e2b_llm
from src.agents.planner import plan_with_llm
from src.agents.coder import run_plan_item
from src.agents.evaluator import (
    evaluate_insight_llm,
    evaluate_plans_llm,
    evaluate_profile_llm,
    evaluate_report_llm,
)
from src.agents.reporter import render_report_llm


class GraphState(TypedDict):
    run_dir: Path
    dataset_remote_path: str
    catalog: Dict[str, Any]
    retries_left: int
    profile: Optional[Profile]
    plans: List[PlanItem]
    current_plan: Optional[PlanItem]
    results: Annotated[List[InsightResult], add]
    last_result: Optional[InsightResult]
    last_eval: Optional[EvalReport]
    artifacts: Annotated[List[str], add]
    logs: Annotated[List[str], add]


def build_graph(session: E2BSession, max_runtime_s: int = 60):
    graph = StateGraph(GraphState)

    def profiler_node(state: GraphState) -> Dict:
        profile = profile_with_e2b_llm(session, state["dataset_remote_path"], max_runtime_s)
        return {"profile": profile}

    def eval_profiler_node(state: GraphState) -> Dict:
        globals_cfg = state["catalog"].get("globals", {}) if state.get("catalog") else {}
        min_rows = int(globals_cfg.get("min_rows", 1))
        er = evaluate_profile_llm(state["profile"].n_rows if state.get("profile") else 0, min_rows)
        return {"last_eval": er}

    def planner_node(state: GraphState) -> Dict:
        plans = plan_with_llm(state["profile"], state["catalog"]) if state.get("profile") else []
        return {"plans": plans}

    def eval_planner_node(state: GraphState) -> Dict:
        er = evaluate_plans_llm(len(state.get("plans", [])))
        return {"last_eval": er}

    def fanout_node(state: GraphState):
        items = [p for p in state.get("plans", []) if p.applicable]
        return [Send("coder", {"current_plan": p}) for p in items]

    def coder_node(state: GraphState) -> Dict:
        p = state.get("current_plan")
        if p is None:
            return {}
        result, code_used = run_plan_item(
            session,
            p,
            state["dataset_remote_path"],
            max_runtime_s,
            state["run_dir"],
        )
        return {"last_result": result, "results": [result], "logs": [code_used]}

    def eval_insight_node(state: GraphState) -> Dict:
        p = state.get("current_plan")
        r = state.get("last_result")
        if not p or not r:
            return {"last_eval": EvalReport(stage="evaluator", passed=True, score=1.0, issues=[])}
        er = evaluate_insight_llm(p, r, code_used=state.get("logs", [""]) and state.get("logs")[ -1 ])
        return {"last_eval": er}

    def join_node(state: GraphState) -> Dict:
        # No-op: results were appended; this acts as a barrier
        return {}

    def reporter_node(state: GraphState) -> Dict:
        render_report_llm(state.get("results", []), state.get("plans", []), state.get("catalog", {}), state["run_dir"])
        return {}

    def eval_reporter_node(state: GraphState) -> Dict:
        wrote = (state["run_dir"] / "report.md").exists()
        er = evaluate_report_llm(wrote)
        return {"last_eval": er}

    def gate_after_eval(state: GraphState) -> str:
        er = state.get("last_eval")
        if er and not er.passed and state.get("retries_left", 0) > 0:
            return "retry"
        return "next"

    graph.add_node("profiler", profiler_node)
    graph.add_node("eval_profiler", eval_profiler_node)
    graph.add_node("planner", planner_node)
    graph.add_node("eval_planner", eval_planner_node)
    graph.add_node("fanout", fanout_node)
    graph.add_node("coder", coder_node)
    graph.add_node("eval_insight", eval_insight_node)
    graph.add_node("join", join_node)
    graph.add_node("reporter", reporter_node)
    graph.add_node("eval_reporter", eval_reporter_node)

    graph.set_entry_point("profiler")
    graph.add_edge("profiler", "eval_profiler")
    graph.add_conditional_edges(
        "eval_profiler",
        lambda s: "retry" if (s.get("last_eval") and not s["last_eval"].passed and s.get("retries_left", 0) > 0) else "next",
        {"retry": "profiler", "next": "planner"},
    )
    graph.add_edge("planner", "eval_planner")
    graph.add_conditional_edges(
        "eval_planner",
        lambda s: "retry" if (s.get("last_eval") and not s["last_eval"].passed and s.get("retries_left", 0) > 0) else "next",
        {"retry": "planner", "next": "fanout"},
    )

    # Fan-out coder work across applicable plans
    graph.add_edge("fanout", "join")  # ensure join runs after all sends
    graph.add_edge("coder", "eval_insight")
    graph.add_conditional_edges(
        "eval_insight",
        lambda s: "retry" if (s.get("last_eval") and not s["last_eval"].passed and s.get("retries_left", 0) > 0) else "next",
        {"retry": "coder", "next": "join"},
    )

    graph.add_edge("join", "reporter")
    graph.add_edge("reporter", "eval_reporter")
    graph.add_conditional_edges(
        "eval_reporter",
        lambda s: "retry" if (s.get("last_eval") and not s["last_eval"].passed and s.get("retries_left", 0) > 0) else "end",
        {"retry": "reporter", "end": END},
    )

    return graph.compile()

