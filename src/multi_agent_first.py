from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Annotated, TypedDict

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# LangChain / LangGraph
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

# E2B Code Interpreter SDK - sync API
from e2b_code_interpreter import Sandbox

# -----------------------------
# Configuration
# -----------------------------
load_dotenv()

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini")
MAX_REVIEW_LOOPS = int(os.getenv("MAX_REVIEW_LOOPS", "5"))
NO_PROGRESS_PATIENCE = int(os.getenv("NO_PROGRESS_PATIENCE", "2"))
DATA_PATH = os.getenv("DATA_PATH", "pedestrian_data_tabulated.csv")
SELECTED_INSIGHT_ID = os.getenv("SELECTED_INSIGHT_ID", "7")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
RUN_ID = os.getenv("RUN_ID", time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])

RUN_DIR = Path("runs") / RUN_ID
CHARTS_DIR = Path("charts")
RUN_DIR.mkdir(parents=True, exist_ok=True)
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(RUN_DIR / "pipeline.log", encoding="utf-8")],
)

DEFAULT_PY_PACKAGES: List[str] = ["pandas", "numpy", "matplotlib", "seaborn", "scikit-learn"]

# -----------------------------
# Insights (unchanged semantics)
# -----------------------------
with open("./insights.json", encoding="utf-8") as f:
    d = f.read()
    INSIGHTS = json.loads(d)


# -----------------------------
# Structured models for reliable agent IO
# -----------------------------
class PlanOut(BaseModel):
    steps: List[str]
    acceptance_criteria: List[str]
    risks: List[str]
    metrics: List[str]
    dependencies: List[str]
    required_plots: List[str]

class ReviewOut(BaseModel):
    approved: bool
    issues: List[str]
    change_requests: List[str]
    summary: str

# -----------------------------
# Pipeline state (TypedDict + add_messages)
# -----------------------------
class PipelineState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    user_request: str
    data_locator: Dict[str, Any]
    schema: Optional[Dict[str, Any]]
    plan_json: Optional[Dict[str, Any]]
    last_tool_output: Optional[Dict[str, Any]]
    review_json: Optional[Dict[str, Any]]
    iterations: int
    approved: bool
    final_report_md: Optional[str]
    last_stdout_hash: Optional[str]
    stagnation_count: int

# -----------------------------
# Utilities
# -----------------------------
def parse_json_safely(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        try:
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1:
                return json.loads(text[start : end + 1])
        except Exception:
            pass
    return {"raw": text}

def get_insight_by_id(insights: List[Dict[str, Any]], insight_id: str) -> Optional[Dict[str, Any]]:
    for rec in insights:
        if str(rec.get("id")) == str(insight_id):
            return rec
    return None

def save_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def save_json(path: Path, obj: Any) -> None:
    save_text(path, json.dumps(obj, indent=2, ensure_ascii=False))

# -----------------------------
# Models
# -----------------------------
analyst_llm = ChatOpenAI(model=OPENAI_MODEL)
coder_llm = ChatOpenAI(model=OPENAI_MODEL)
review_llm = ChatOpenAI(model=OPENAI_MODEL)
sum_llm = ChatOpenAI(model=OPENAI_MODEL)

# -----------------------------
# E2B sandbox manager + tool
# -----------------------------
class _E2BSandboxManager:
    """Single sync Sandbox per run. Uses set_timeout and kill as per SDK."""
    def __init__(self):
        self._sbx: Optional[Sandbox] = None
        self._lock = threading.Lock()

    def _ensure(self) -> Sandbox:
        if self._sbx is None:
            with self._lock:
                if self._sbx is None:
                    timeout_sec = int(os.getenv("E2B_TIMEOUT_SEC", "300"))
                    # Sync Sandbox constructor supports timeout
                    self._sbx = Sandbox.create()
        return self._sbx  # type: ignore[return-value]

    def kill(self) -> None:
        with self._lock:
            if self._sbx is not None:
                try:
                    self._sbx.kill()  # :contentReference[oaicite:4]{index=4}
                except Exception:
                    pass
                self._sbx = None

    def upload_file(self, fobj, remote_dir: str = "/workspace/data") -> Dict[str, str]:
        sbx = self._ensure()
        try:
            sbx.commands.run(f"mkdir -p {remote_dir}")
        except Exception:
            pass
        fname = getattr(fobj, "name", f"uploaded_{uuid.uuid4().hex[:8]}")
        base = os.path.basename(fname)
        remote_path = f"{remote_dir}/{base}"
        data = fobj.read()
        sbx.files.write(remote_path, data)
        return {"remote_path": remote_path, "name": base}

    def ensure_python_packages(self, packages: List[str]) -> List[str]:
        if not packages:
            return []
        script = (
            "import importlib.util, json\n"
            f"pkgs = {repr(packages)}\n"
            "missing = [p for p in pkgs if importlib.util.find_spec(p) is None]\n"
            "print(json.dumps({'missing': missing}))\n"
        )
        res = self.run_code(script)
        missing = []
        try:
            missing = json.loads(res.get("stdout", "{}")).get("missing", [])
        except Exception:
            pass
        if missing:
            self._ensure().commands.run("pip install --disable-pip-version-check -q " + " ".join(missing))
        return missing

    def run_code(self, code: str) -> Dict[str, Any]:
        sbx = self._ensure()
        stdout_buf: List[str] = []
        stderr_buf: List[str] = []
        results: List[Any] = []

        # Accept Any to satisfy static typing for E2B OutputMessage
        def _on_stdout(d: Any) -> None:
            try:
                stdout_buf.append(d.get("line") if isinstance(d, dict) else str(d))
            except Exception:
                stdout_buf.append(str(d))

        def _on_stderr(d: Any) -> None:
            try:
                stderr_buf.append(d.get("line") if isinstance(d, dict) else str(d))
            except Exception:
                stderr_buf.append(str(d))

        def _on_result(r: Any) -> None:
            results.append(r)

        exec_res = sbx.run_code(code, on_stdout=_on_stdout, on_stderr=_on_stderr, on_result=_on_result)

        artifacts: List[Dict[str, str]] = []

        def _maybe_save_png(obj: Any) -> Optional[str]:
            b64 = None
            if hasattr(obj, "png"):
                b64 = getattr(obj, "png")
            elif isinstance(obj, dict):
                b64 = obj.get("png")
            if b64:
                try:
                    name = f"chart_{uuid.uuid4().hex[:8]}.png"
                    path = CHARTS_DIR / name
                    with open(path, "wb") as fh:
                        fh.write(base64.b64decode(b64))
                    return str(path)
                except Exception:
                    return None
            return None

        for item in getattr(exec_res, "results", []) or results:
            p = _maybe_save_png(item)
            if p:
                artifacts.append({"file": p})

        out = {
            "stdout": "".join(stdout_buf),
            "stderr": "".join(stderr_buf),
            "results": getattr(exec_res, "results", []) or results,
            "artifacts": artifacts,
        }
        try:
            # parse last JSON object from stdout
            last_json = None
            for line in reversed(out["stdout"].splitlines()):
                cand = line.strip()
                if cand.startswith("{") and cand.endswith("}"):
                    last_json = json.loads(cand)
                    break
            if last_json and isinstance(last_json.get("figures"), list):
                for fig_path in last_json["figures"]:
                    try:
                        # read bytes from sandbox and save locally
                        data = sbx.files.read(fig_path)  # bytes iterator or bytes depending on SDK
                        # normalise to bytes
                        if not isinstance(data, (bytes, bytearray)):
                            data = b"".join(data)
                        name = f"chart_{uuid.uuid4().hex[:8]}.png"
                        local_path = CHARTS_DIR / name
                        with open(local_path, "wb") as fh:
                            fh.write(data)
                        artifacts.append({"file": str(local_path)})
                    except Exception:
                            pass
        except Exception:
            pass

        save_json(RUN_DIR / "last_exec.json", out)
        return out

_E2B = _E2BSandboxManager()

class _ToolInput(BaseModel):
    python_code: str = Field(..., description="Complete Python script to run in the E2B sandbox")

def _e2b_tool_func(python_code: str) -> str:
    out = _E2B.run_code(python_code)
    return json.dumps(out)

E2B_TOOL = StructuredTool.from_function(
    name="e2b_data_analysis",
    description="Run Python inside an isolated E2B sandbox. Argument: python_code.",
    func=_e2b_tool_func,
    args_schema=_ToolInput,
)

# -----------------------------
# Prompts
# -----------------------------
schema_sys = (
    "You are the Schema Agent. Profile the dataset to produce a concise JSON schema.\n"
    "Your output must be valid JSON with keys: columns[], dtypes, row_count, null_counts, sample_values.\n"
    "No markdown or commentary."
)
planner_sys = (
    "You are the Planner Agent. You turn a selected insight specification and a data schema into a concrete plan.\n"
    "Return one JSON object: steps[], acceptance_criteria[], risks[], metrics[], dependencies[], required_plots[]."
)
coder_sys = (
    "You are the Coder-Executor Agent. Write Python that runs in an E2B sandbox via the tool call `e2b_data_analysis`.\n"
    "Rules:\n"
    "- You MUST call the tool with the argument name `python_code`.\n"
    "- Write a complete, runnable script. No markdown fences.\n"
    "- Use REMOTE_DATA_PATH to read the CSV.\n"
    "- Install missing packages at runtime if required.\n"
    "- Save figures as PNG files under /workspace/figures and ALSO call plt.show().\n"
    "- End by printing ONE JSON line with keys: metrics, tables, figures, notes, where figures is a list of absolute file paths you saved.\n"
    "- Fail fast with informative exceptions."
)

reviewer_sys = (
    "You are the Reviewer Agent. Evaluate the latest execution against acceptance_criteria.\n"
    "Return only JSON with fields: approved:boolean, issues[], change_requests[], summary."
)
summariser_sys = (
    "You are the Summariser Agent. Produce a final Markdown report for the user.\n"
    "If helpful, you may call `e2b_data_analysis` to produce one presentational chart.\n"
    "Keep it concise with headings and bullets."
)

schema_prompt = ChatPromptTemplate.from_messages(
    [("system", schema_sys), ("human", "Dataset details: {data_locator}\nRemote path: {remote_path}\nReturn JSON only.")]
)
planner_prompt = ChatPromptTemplate.from_messages(
    [("system", planner_sys), ("human", "User goal: {user_request}\nSchema: {schema_json}\nINSIGHT: {insight_json}\nReturn JSON only.")]
)
coder_prompt = ChatPromptTemplate.from_messages(
    [("system", coder_sys), ("human", "User goal: {user_request}\nSelected insight: {insight_name}\nPlan: {plan_json}\nREMOTE_DATA_PATH: {remote_path}\nRun via one e2b_data_analysis tool call.")]
)
review_prompt = ChatPromptTemplate.from_messages(
    [("system", reviewer_sys), ("human", "Acceptance criteria: {acceptance}\nLatest outputs: {outputs}\nReturn JSON only.")]
)
sum_prompt = ChatPromptTemplate.from_messages(
    [("system", summariser_sys), ("human", "User goal: {user_request}\nInsight: {insight_name}\nPlan summary: {plan_short}\nKey outputs: {outputs_short}\nREMOTE_DATA_PATH: {remote_path}")]
)

# -----------------------------
# Node implementations
# -----------------------------
def schema_agent(state: PipelineState) -> Dict[str, Any]:
    with open(state["data_locator"]["local_path"], "rb") as f:
        uploaded = _E2B.upload_file(f, remote_dir="/workspace/data")
    remote_path = uploaded["remote_path"]
    state["data_locator"]["remote_path"] = remote_path
    logging.info("Uploaded dataset to sandbox: %s", remote_path)

    installed = _E2B.ensure_python_packages(DEFAULT_PY_PACKAGES)
    if installed:
        logging.info("Installed packages: %s", installed)

    py = f"""
import json, pandas as pd
p = r"{remote_path}"
df = pd.read_csv(p)
row_count = int(df.shape[0])
cols = list(df.columns)
dtypes = {{c: str(t) for c, t in df.dtypes.items()}}
null_counts = {{c: int(df[c].isna().sum()) for c in cols}}
samples = {{c: df[c].dropna().head(3).tolist() for c in cols[:min(3, len(cols))]}}
print(json.dumps({{
    "columns": cols,
    "dtypes": dtypes,
    "row_count": row_count,
    "null_counts": null_counts,
    "sample_values": samples
}}))
"""
    exec_out = _E2B.run_code(py)
    schema_json = parse_json_safely(exec_out.get("stdout", ""))

    # Soft validation
    try:
        # Minimal check to ensure required keys exist
        for key in ("columns", "dtypes", "row_count", "null_counts", "sample_values"):
            _ = schema_json[key]
    except Exception:
        logging.warning("Schema payload missing keys, proceeding with raw payload")

    save_json(RUN_DIR / "schema.json", schema_json)
    return {"messages": [AIMessage(content=json.dumps(schema_json))], "schema": schema_json, "data_locator": state["data_locator"]}

def planner_agent(state: PipelineState) -> Dict[str, Any]:
    insight = get_insight_by_id(INSIGHTS, SELECTED_INSIGHT_ID)
    if not insight:
        raise ValueError(f"Insight id {SELECTED_INSIGHT_ID} not found.")
    llm_struct = analyst_llm.with_structured_output(PlanOut, strict=True)
    msg_list = planner_prompt.format_messages(
        user_request=state["user_request"],
        schema_json=json.dumps(state["schema"], ensure_ascii=False),
        insight_json=json.dumps(insight, ensure_ascii=False),
    )
    plan = llm_struct.invoke(msg_list).model_dump()
    save_json(RUN_DIR / "plan.json", plan)
    return {"messages": [AIMessage(content=json.dumps(plan))], "plan_json": plan}

def coder_agent(state: PipelineState) -> Dict[str, Any]:
    insight = get_insight_by_id(INSIGHTS, SELECTED_INSIGHT_ID) or {}
    llm_with_tools = coder_llm.bind_tools([E2B_TOOL], tool_choice=E2B_TOOL.name)
    msg_list = coder_prompt.format_messages(
        user_request=state["user_request"],
        insight_name=insight.get("name", ""),
        plan_json=json.dumps(state["plan_json"], ensure_ascii=False),
        remote_path=state["data_locator"].get("remote_path"),
    )
    messages = state["messages"] + msg_list
    ai = llm_with_tools.invoke(messages)
    return {"messages": [ai]}

def collect_tool_output(state: PipelineState) -> Dict[str, Any]:
    last_tool: Optional[ToolMessage] = None
    for m in reversed(state["messages"]):
        if isinstance(m, ToolMessage):
            last_tool = m
            break
    parsed: Dict[str, Any] = {}
    if last_tool:
        parsed = parse_json_safely(last_tool.content)
    save_text(RUN_DIR / "stdout.txt", parsed.get("stdout", ""))
    save_text(RUN_DIR / "stderr.txt", parsed.get("stderr", ""))
    if parsed.get("artifacts"):
        save_json(RUN_DIR / "artifacts.json", parsed["artifacts"])
    return {"last_tool_output": parsed}

def reviewer_agent(state: PipelineState) -> Dict[str, Any]:
    acceptance = state.get("plan_json", {}).get("acceptance_criteria", [])
    outputs_light = {
        "stdout": (state.get("last_tool_output") or {}).get("stdout", "")[-2000:],
        "stderr": (state.get("last_tool_output") or {}).get("stderr", "")[-2000:],
        "artifacts": (state.get("last_tool_output") or {}).get("artifacts", []),
    }
    llm_struct = review_llm.with_structured_output(ReviewOut, strict=True)
    msg_list = review_prompt.format_messages(
        acceptance=json.dumps(acceptance, ensure_ascii=False),
        outputs=json.dumps(outputs_light, ensure_ascii=False),
    )
    review = llm_struct.invoke(msg_list).model_dump()
    save_json(RUN_DIR / f"review_{state.get('iterations',0)+1}.json", review)

    stdout = (state.get("last_tool_output") or {}).get("stdout", "")
    stdout_hash = hashlib.sha256(stdout.encode("utf-8")).hexdigest() if stdout else ""
    stagnation = state.get("stagnation_count", 0)
    stagnation = stagnation + 1 if stdout_hash and stdout_hash == state.get("last_stdout_hash") else 0

    return {
        "messages": [AIMessage(content=json.dumps(review))],
        "review_json": review,
        "approved": bool(review.get("approved")),
        "iterations": state.get("iterations", 0) + 1,
        "last_stdout_hash": stdout_hash,
        "stagnation_count": stagnation,
    }

def summariser_agent(state: PipelineState) -> Dict[str, Any]:
    insight = get_insight_by_id(INSIGHTS, SELECTED_INSIGHT_ID) or {}
    outputs_short = {
        "stderr": (state.get("last_tool_output") or {}).get("stderr", "")[-400:],
        "artifacts": (state.get("last_tool_output") or {}).get("artifacts", []),
    }
    plan_short = state.get("plan_json", {}).get("steps", [])[:6]
    llm = sum_llm.bind_tools([E2B_TOOL])
    msg_list = sum_prompt.format_messages(
        user_request=state["user_request"],
        insight_name=insight.get("name", ""),
        plan_short=json.dumps(plan_short, ensure_ascii=False),
        outputs_short=json.dumps(outputs_short, ensure_ascii=False),
        remote_path=state["data_locator"].get("remote_path"),
    )
    messages = state["messages"] + msg_list
    ai = llm.invoke(messages)
    content = ai.content if isinstance(ai, AIMessage) else str(ai)
    save_text(RUN_DIR / "final_report.md", content or "")
    return {"messages": [ai], "final_report_md": content}

# -----------------------------
# Build graph
# -----------------------------
def build_graph() -> StateGraph:
    g = StateGraph(PipelineState)

    g.add_node("schema", schema_agent)
    g.add_node("planner", planner_agent)
    g.add_node("coder", coder_agent)
    g.add_node("tools", ToolNode([E2B_TOOL]))
    g.add_node("collect", collect_tool_output)
    g.add_node("reviewer", reviewer_agent)
    g.add_node("summariser", summariser_agent)

    g.add_edge(START, "schema")
    g.add_edge("schema", "planner")
    g.add_edge("planner", "coder")
    # Use prebuilt condition directly; map "__end__" to reviewer
    g.add_conditional_edges(
        "coder",
        tools_condition,
        {"tools": "tools", "action": "tools", "__end__": "reviewer"}
    )
    g.add_edge("tools", "collect")
    g.add_edge("collect", "reviewer")

    def after_reviewer(state: PipelineState) -> str:
        if state.get("approved"):
            return "summariser"
        if state.get("iterations", 0) >= MAX_REVIEW_LOOPS:
            logging.info("Reached loop cap")
            return "summariser"
        if state.get("stagnation_count", 0) >= NO_PROGRESS_PATIENCE:
            logging.info("Detected stagnation")
            return "summariser"
        return "coder"

    g.add_conditional_edges("reviewer", after_reviewer, {"coder": "coder", "summariser": "summariser"})
    g.add_edge("summariser", END)
    return g

# -----------------------------
# Entrypoint
# -----------------------------
def run_pipeline(user_request: str) -> Tuple[PipelineState, Any]:
    data_path = Path(DATA_PATH)
    if not data_path.exists():
        raise FileNotFoundError(f"DATA_PATH not found: {data_path}")

    graph = build_graph().compile()

    # Pass a plain dict to satisfy static checkers that dislike TypedDict inputs
    state = {
        "messages": [SystemMessage(content=f"Multi-agent analysis pipeline run_id={RUN_ID}"), HumanMessage(content=user_request)],
        "user_request": user_request,
        "data_locator": {"type": "csv", "local_path": str(data_path.resolve())},
        "schema": None,
        "plan_json": None,
        "last_tool_output": None,
        "review_json": None,
        "iterations": 0,
        "approved": False,
        "final_report_md": None,
        "last_stdout_hash": None,
        "stagnation_count": 0,
    }

    try:
        final_state: PipelineState = graph.invoke(state)  # type: ignore[assignment]
    finally:
        _E2B.kill()

    if final_state.get("final_report_md"):
        (Path("outputs")).mkdir(exist_ok=True)
        save_text(Path("outputs") / "final_report.md", final_state["final_report_md"])

    save_json(RUN_DIR / "final_state.json", {k: v for k, v in final_state.items() if k != "messages"})
    return final_state, graph

if __name__ == "__main__":
    user_goal = os.getenv(
        "USER_GOAL",
        "Analyse pedestrian counts over time and highlight outliers, trends and seasonal patterns",
    )
    print(f"Starting pipeline... model={OPENAI_MODEL}, run_id={RUN_ID}")
    state, _ = run_pipeline(user_goal)
    print("\nFinal report preview:\n")
    print("\n".join((state.get("final_report_md") or "").splitlines()[:60]))
    print(f"\nArtefacts: {CHARTS_DIR.resolve()} and {RUN_DIR.resolve()}")
