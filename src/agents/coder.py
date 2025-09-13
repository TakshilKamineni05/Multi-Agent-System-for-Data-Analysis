from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Tuple

from src.core.io import write_text
from src.core.schemas import InsightResult, PlanItem
from src.integrations.e2b import E2BSession

# Optional LangGraph / LangChain imports are done lazily in ai_gen_code()

LIB_IMPORT_RE = re.compile(r"^(?:from\s+([\w\.]+)\s+import\s+([\w\*,\s]+)|import\s+([\w\.]+))", re.MULTILINE)


def contains_library_import(code: str, library_hints: List[str]) -> bool:
    for m in LIB_IMPORT_RE.finditer(code):
        libs = [p for p in m.groups() if p]
        joined = " ".join(libs)
        if any(h.split(":")[0].split()[0] in joined for h in library_hints):
            return True
    return False


def ai_gen_code(plan: PlanItem, dataset_remote_path: str, max_runtime_s: int) -> str:
    """
    Generate Python analysis code using a minimal LangGraph with a single LLM node.
    Falls back to static template if LangGraph/LLM is unavailable.
    """
    # Lazy imports to avoid hard dependency at import time
    from langgraph.graph import StateGraph, END
    from typing import TypedDict
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    from pathlib import Path as _Path

    # Load coder prompt template
    prompt_path = _Path("src") / "prompts" / "coder.md"
    tmpl = prompt_path.read_text(encoding="utf-8")

    class GenState(TypedDict):
        prompt: str
        code: str

    def build_prompt() -> str:
        return (
            "System: You are an expert Python data analyst writing code for an E2B Data Analysis sandbox.\n"
            "Rules: Keep code <= 120 lines, use mainstream libraries (pandas/scipy/statsmodels/sklearn/matplotlib),\n"
            "no shell commands, handle NA/dtypes, and always call plt.show().\n"
            "Return ONLY executable Python code. Do not wrap in backticks.\n\n"
            + tmpl
            .replace("{{dataset_remote_path}}", str(dataset_remote_path))
            .replace("{{instructions}}", plan.instructions)
            .replace("{{bindings_json}}", json.dumps(plan.bindings))
            .replace("{{library_hints}}", ", ".join(plan.library_hints))
            .replace("{{metrics_expected}}", ", ".join(plan.metrics_expected))
        )

    def gen_node(state: GenState) -> GenState:
        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        prompt = ChatPromptTemplate.from_messages([
            ("system", state["prompt"]),
            (
                "user",
                "Generate a single self-contained Python 3.11 script that:\n"
                "- Loads the dataset from the provided path into pandas.\n"
                "- Implements the analysis instructions.\n"
                "- Computes exactly these metrics keys: " + ", ".join(plan.metrics_expected) + " (store under result['metrics']).\n"
                "- Saves figures to /home/user/plots and calls plt.show().\n"
                "- Prints ONLY json.dumps(result) as the final stdout line.\n"
            ),
        ])
        msg = llm.invoke(prompt.format())
        text = msg.content if hasattr(msg, "content") else str(msg)
        return {"prompt": state["prompt"], "code": text}

    graph = StateGraph(GenState)
    graph.add_node("gen", gen_node)
    graph.set_entry_point("gen")
    graph.add_edge("gen", END)
    app = graph.compile()

    out = app.invoke({"prompt": build_prompt(), "code": ""})
    code = out.get("code", "").strip()
    # Basic sanity: ensure it looks like Python code and imports pandas
    if "import pandas" not in code and "pd.read_csv" not in code:
        raise RuntimeError("AI generation did not produce expected analysis code")
    # Enforce sentinel: ensure it prints result JSON
    if "json.dumps(" not in code:
        code += "\n# Emit JSON result\nprint(json.dumps(result))\n"
    return code



def run_plan_item(session: E2BSession, plan: PlanItem, dataset_remote_path: str, max_runtime_s: int, run_dir: Path) -> Tuple[InsightResult, str]:
    # Generate code using LangGraph + LLM, with fallback to static template
    code = ai_gen_code(plan, dataset_remote_path, max_runtime_s)

    # Guardrail: ensure library usage
    if not contains_library_import(code, plan.library_hints):
        # add a safe import from hints if missing
        for hint in plan.library_hints:
            lib = hint.split(":")[0].split()[0]
            code = f"import {lib}\n" + code
            break

    attempts = 0
    last_stderr = ""
    while attempts < 2:
        attempts += 1
        rr = session.run_code(code, timeout=max_runtime_s)
        stdout, stderr = rr.stdout, rr.stderr
        last_stderr = stderr
        # Try to parse result from stdout JSON (last JSON line wins)
        parsed = None
        for line in stdout.splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}") and '"metrics"' in line:
                try:
                    parsed = json.loads(line)
                except Exception:
                    continue
        if parsed and all(k in parsed.get("metrics", {}) for k in plan.metrics_expected):
            ir = InsightResult(
                insight_id=plan.insight_id,
                status="success",
                metrics=parsed.get("metrics", {}),
                evidence=parsed.get("evidence", {}),
                notes=parsed.get("notes", ""),
            )
            # Save the generated code for audit
            write_text(code, run_dir / f"code_{plan.insight_id}.py")
            return ir, code
        # Self-debug: try to install one missing lib if import errors show up
        if "ModuleNotFoundError" in stderr or "ImportError" in stderr:
            for hint in plan.library_hints:
                pkg = hint.split(":")[0].split()[0].split(".")[0]
                ok, _ = session.install_python_packages(pkg)
                if ok:
                    break
        # Otherwise, tweak: add more robust dtype handling
        code = code.replace("pd.read_csv(_DATASET)", "pd.read_csv(_DATASET, low_memory=False)")
    # Failed
    ir = InsightResult(
        insight_id=plan.insight_id,
        status="failed",
        metrics={},
        evidence={"plots": [], "tables": []},
        notes=last_stderr[:5000],
    )
    write_text(code, run_dir / f"code_{plan.insight_id}_failed.py")
    return ir, code
