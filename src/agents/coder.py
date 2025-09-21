# ──────────────────────────────────────────────────────────────────────────────
# File: src/agents/coder.py
# Purpose: Coder agent executes the Planner's steps by generating and running
#          Python code in the E2B sandbox. Uses OpenAI tool calling and returns
#          a structured, validated CoderOutput.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import Dict, Any, List, Optional
import json

from openai import OpenAI
from pydantic import ValidationError

from src.schemas.models import (
    DatasetRef,
    InsightSpec,
    ProfilerOutput,
    PlannerOutput,
    AiArgs, CoderOutput, ExecutionLog,
)
from pydantic import BaseModel, Field
from src.schemas.tools import TOOL_SCHEMAS
from src.tools.executor import execute_tool_call

_ALLOWED_TOOLS = [
    "e2b.run_python",
    "e2b.install_python_packages",  # optional: SDK will filter preinstalled
]


DEFAULT_SYSTEM_PROMPT = (
    "You are the Coder agent. Execute the Planner's steps by writing Python code "
    "to run inside an isolated E2B sandbox. Follow these rules strictly:\n"
    "- Prefer robust libraries over handwritten math (pandas, numpy, scipy, statsmodels, matplotlib, seaborn).\n"
    "- If imports fail, consider installing via the tool 'e2b.install_python_packages' (never inside code).\n"
    "- Do NOT access the network or external services.\n"
    "- Save any figures to '/home/user/plots' so they are collected as artifacts.\n"
    "- Keep iterations minimal: fix errors based on stderr and re-run.\n"
    "- At the end, produce a CoderOutput with 'result_payload' containing all fields required by the acceptance criteria."
)


def _summarize_columns(profile: ProfilerOutput) -> str:
    parts = []
    for c in profile.columns:
        parts.append(f"- {c.name} (dtype={c.dtype}, missing={c.missing_pct}%, distinct={c.distinct_count})")
    return "\n".join(parts) if parts else "(no columns)"


def _build_user_prompt(dataset: DatasetRef, insight: InsightSpec, profile: ProfilerOutput, plan: PlannerOutput, prior_feedback: Optional[str]) -> str:
    return (
            f"DATASET_PATH: {dataset.csv_path}\n"
            f"INSIGHT ID: {insight.id}\nTITLE: {insight.title}\n\n"
            f"INSTRUCTIONS:\n{insight.instructions}\n\n"
            f"ACCEPTANCE CRITERIA (JSON):\n{json.dumps(insight.acceptance_criteria, indent=2)}\n\n"
            f"PROFILE SUMMARY:\nRow count: {profile.row_count}\nColumns:\n{_summarize_columns(profile)}\n\n"
            f"DATASET DESCRIPTION:\n{profile.dataset_detailed_description}\n\n"
            f"PLANNER OUTPUT (Steps):\n" + "\n".join([f"{i+1}. {s.description}\n    why: {s.reasoning}" for i, s in enumerate(plan.plan)]) + "\n\n"
            + (f"PRIOR FEEDBACK:\n{prior_feedback}\n\n" if prior_feedback else "")
            + "Write and run code step-by-step via tool calls. After successful execution, return a CoderOutput."
    )


class Coder:
    """Coder agent driving E2B via OpenAI tool calls until it can return a CoderOutput."""

    def __init__(self, ai: AiArgs, max_tool_iters: int = 12) -> None:
        self.client: OpenAI = ai.openai
        self.model: str = ai.model
        self.max_tool_iters = max_tool_iters
        self._tool_defs = [
            TOOL_SCHEMAS[k]["function"] for k in _ALLOWED_TOOLS if k in TOOL_SCHEMAS
        ]

    def run(
            self,
            dataset: DatasetRef,
            insight: InsightSpec,
            profile: ProfilerOutput,
            plan: PlannerOutput,
            prior_feedback: Optional[str] = None,
    ) -> CoderOutput:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(dataset, insight, profile, plan, prior_feedback)

        # Start a run with tools enabled
        resp = self.client.responses.create(
            model=self.model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            tools=[{"type": "function", "function": t} for t in self._tool_defs],
        )

        logs: List[ExecutionLog] = []
        iters = 0

        while True:
            iters += 1
            if iters > self.max_tool_iters:
                # Try to force a final parse with accumulated context
                try:
                    parsed = self.client.responses.parse(
                        model=self.model,
                        input=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                            {"role": "assistant", "content": resp.output_text},
                        ],
                        text_format=CoderOutput,
                    )
                    out = parsed.output_parsed
                    out.logs.extend(logs)
                    return out
                except Exception:
                    # Return best-effort failure with logs
                    return CoderOutput(success=False, result_payload={"error": "max iterations reached"}, logs=logs)

            tool_uses: List[Dict[str, Any]] = []
            for item in (resp.output or []):
                if item.get("type") == "tool_use":
                    tool_uses.append(item)

            if not tool_uses:
                # No tools requested: attempt to parse final structured output
                try:
                    parsed = self.client.responses.parse(
                        model=self.model,
                        input=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                            {"role": "assistant", "content": resp.output_text},
                        ],
                        text_format=CoderOutput,
                    )
                    out = parsed.output_parsed
                    out.logs.extend(logs)
                    return out
                except Exception:
                    # Ask the model (implicitly) to proceed by echoing the same context
                    # If it can't produce structured output, continue the loop
                    pass

            tool_outputs = []
            for call in tool_uses:
                tool_name = call.get("name")
                call_id = call.get("id")
                args = call.get("input", {}) or {}

                # Hard guardrails: no networking, no shell. Encourage library usage.
                if tool_name == "e2b.run_python":
                    code = args.get("code", "")
                    # Soft lint: discourage !pip in code; prefer install tool
                    if "!pip install" in code or "pip install" in code:
                        tool_outputs.append({
                            "tool_call_id": call_id,
                            "output": json.dumps({"error": "Do not install inside code. Use e2b.install_python_packages tool instead."}),
                        })
                        continue

                    result_json = execute_tool_call(tool_name, args, allowed_tools=_ALLOWED_TOOLS)
                    try:
                        payload = json.loads(result_json)
                    except Exception:
                        payload = {"stdout": "", "stderr": result_json, "artifacts": []}

                    logs.append(ExecutionLog(
                        code=code,
                        stdout=str(payload.get("stdout", "")),
                        stderr=str(payload.get("stderr", "")),
                        artifacts=list(payload.get("artifacts", []) or []),
                    ))

                    tool_outputs.append({"tool_call_id": call_id, "output": result_json})
                    continue

                if tool_name == "e2b.install_python_packages":
                    # Enforce JSON shape: {"packages": ["name", ...]}
                    pkgs = args.get("packages", [])
                    if not isinstance(pkgs, list) or not all(isinstance(p, str) for p in pkgs):
                        tool_outputs.append({
                            "tool_call_id": call_id,
                            "output": json.dumps({"error": "'packages' must be a list[str]"}),
                        })
                        continue

                    result_json = execute_tool_call(tool_name, {"packages": pkgs}, allowed_tools=_ALLOWED_TOOLS)
                    tool_outputs.append({"tool_call_id": call_id, "output": result_json})
                    continue

                # Any other tool name is not permitted for Coder
                tool_outputs.append({
                    "tool_call_id": call_id,
                    "output": json.dumps({"error": f"Tool '{tool_name}' not permitted for Coder."}),
                })

            # Continue the run with the tool outputs
            resp = self.client.responses.create(
                model=self.model,
                tool_outputs=tool_outputs,
            )
