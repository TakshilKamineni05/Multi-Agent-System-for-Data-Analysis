from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Dict, List

from src.core.io import write_json, write_text
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from src.core.schemas import InsightResult, PlanItem


def render_report(insights: List[InsightResult], plans: List[PlanItem], catalog: Dict, run_dir: Path) -> None:
    # logger = get_logger("reporter")
    # Map templates
    tmpl_map = {i["id"]: i.get("report_template", "") for i in catalog.get("insights", [])}
    md_lines: List[str] = []
    md_lines.append("# Analysis Report\n")

    detected: List[str] = []
    not_detected: List[str] = []
    not_applicable: List[str] = []

    for res in insights:
        plan = next((p for p in plans if p.insight_id == res.insight_id), None)
        if plan is None:
            continue
        if res.status == "success":
            detected.append(res.insight_id)
        elif plan.applicable:
            not_detected.append(res.insight_id)
        else:
            not_applicable.append(res.insight_id)
        tmpl = tmpl_map.get(res.insight_id, "")
        # Render simple template replacement
        line = tmpl
        for k, v in (res.metrics or {}).items():
            line = line.replace("{{" + k + "}}", str(v))
        # Include figure paths
        figs = res.evidence.get("plots", []) if res.evidence else []
        if line:
            md_lines.append(f"## {res.insight_id}\n")
            md_lines.append(line + "\n")
        for fig in figs:
            # Embed downloaded artifact if exists in run_dir/figs
            # Use relative path
            md_lines.append(f"![figure]({Path('outputs') / run_dir.name / 'figs' / Path(fig).name})\n")

    # Coverage table
    md_lines.append("\n---\n")
    md_lines.append("## Coverage\n")
    md_lines.append(f"- Detected: {', '.join(detected) if detected else 'None'}\n")
    md_lines.append(f"- Not Detected: {', '.join(not_detected) if not_detected else 'None'}\n")
    md_lines.append(f"- Not Applicable: {', '.join(not_applicable) if not_applicable else 'None'}\n")

    write_text("\n".join(md_lines), run_dir / "report.md")
    # Machine-readable
    write_json([asdict(r) for r in insights], run_dir / "insights.json")


def render_report_llm(insights: List[InsightResult], plans: List[PlanItem], catalog: Dict, run_dir: Path) -> None:
    """Use an LLM to produce report.md; still writes insights.json deterministically for reliability."""
    tmpl_map = {i["id"]: i.get("report_template", "") for i in catalog.get("insights", [])}
    payload = {
        "plans": [{"insight_id": p.insight_id, "applicable": p.applicable} for p in plans],
        "results": [
            {
                "insight_id": r.insight_id,
                "status": r.status,
                "metrics": r.metrics,
                "evidence": r.evidence,
            }
            for r in insights
        ],
        "templates": tmpl_map,
    }
    sys_rules = "You are a technical writer. Return only Markdown content."
    prompt = ChatPromptTemplate.from_messages([
        ("system", sys_rules),
        (
            "user",
            "Create a concise Markdown report with sections per detected insight using given templates when available.\n"
            "Payload JSON follows; do not include the JSON itself in the report.\n"
            + json.dumps(payload),
        ),
    ])
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    md = llm.invoke(prompt.format()).content
    write_text(md, run_dir / "report.md")
    write_json([asdict(r) for r in insights], run_dir / "insights.json")
