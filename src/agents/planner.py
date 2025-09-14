from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any, Dict, List

from src.core.io import load_catalog
from src.core.schemas import PlanItem, Profile


def plan_with_llm(profile: Profile, catalog: Dict[str, Any]) -> List[PlanItem]:
    """Use an LLM to decide applicability and bindings per insight.

    Contract: Return a list of PlanItem as per schemas, respecting column names in profile,
    applying catalog requirements (min_rows/roles/types) and copying instructions/library_hints/metrics_expected/quality_gates.
    """
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    import json as _json

    prof_obj = {
        "n_rows": profile.n_rows,
        "columns": [{"name": c.name, "inferred_type": c.inferred_type, "role": c.role} for c in profile.columns],
        "candidate_time_col": profile.candidate_time_col,
        "numeric_cols": profile.numeric_cols,
        "issues": profile.issues,
    }
    sys_rules = (
        "You are a planning agent. Return valid JSON only.\n"
        "Never guess column names; use only those from the profile.\n"
    )
    prompt = ChatPromptTemplate.from_messages([
        ("system", sys_rules),
        (
            "user",
            "Given a dataset profile and an insight catalog, decide applicability and bindings per insight.\n"
            "Profile JSON:\n" + _json.dumps(prof_obj) + "\n\n"
            "Catalog JSON:\n" + _json.dumps(catalog) + "\n\n"
            "Return: a JSON array of items with keys: insight_id, applicable, reason, bindings, instructions, library_hints, metrics_expected, quality_gates.\n"
        ),
    ])
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    text = llm.invoke(prompt.format()).content
    data = _json.loads(text)
    items: List[PlanItem] = []
    for d in data:
        items.append(
            PlanItem(
                insight_id=d["insight_id"],
                applicable=bool(d.get("applicable", True)),
                reason=d.get("reason"),
                bindings=dict(d.get("bindings", {})),
                instructions=str(d.get("instructions", "")),
                library_hints=list(d.get("library_hints", []) or []),
                metrics_expected=list(d.get("metrics_expected", []) or []),
                quality_gates=dict(d.get("quality_gates", {})),
            )
        )
    return items


ROLE_ALIASES = {
    "time": ["date", "time", "timestamp"],
}


def coltype_map(profile: Profile) -> Dict[str, str]:
    return {c.name: c.inferred_type for c in profile.columns}


def available_columns(profile: Profile) -> List[str]:
    return [c.name for c in profile.columns]


def find_binding(profile: Profile, role: str, allowed_types: List[str]) -> str | None:
    # Prefer role match
    for c in profile.columns:
        if c.role == role and (not allowed_types or c.inferred_type in allowed_types):
            return c.name
    # Fallback: heuristics over name
    for c in profile.columns:
        n = c.name.lower()
        if any(alias in n for alias in ROLE_ALIASES.get(role, [])) and (
            not allowed_types or c.inferred_type in allowed_types
        ):
            return c.name
    # Fallback: choose first matching type
    for c in profile.columns:
        if not allowed_types or c.inferred_type in allowed_types:
            return c.name
    return None


def make_plan(profile: Profile, catalog: Dict[str, Any]) -> List[PlanItem]:
    items: List[PlanItem] = []
    globals_cfg = catalog.get("globals", {})
    for ins in catalog.get("insights", []):
        ins_id = ins["id"]
        req = ins.get("requirements", {})
        types = req.get("types", {})
        roles = req.get("roles", {})
        min_rows = req.get("min_rows", 0)
        applicable = True
        reason = None
        if profile.n_rows < max(min_rows, globals_cfg.get("min_rows", 0)):
            applicable = False
            reason = f"min_rows_not_met: {profile.n_rows} < {min_rows}"
        bindings: Dict[str, str] = {}
        if applicable:
            for role, allowed in roles.items():
                allowed_types = types.get(role, [])
                name = find_binding(profile, role, [allowed_types] if isinstance(allowed_types, str) else allowed_types)
                if name is None:
                    applicable = False
                    reason = f"missing_role:{role}"
                    break
                bindings[role] = name
            # Also try to bind 'value' if not in roles but types specify it
            if "value" in types and "value" not in bindings:
                name = find_binding(profile, "value", [types["value"]] if isinstance(types["value"], str) else types["value"])
                if name:
                    bindings["value"] = name
        instructions = ins.get("analysis_instructions", "").strip()
        library_hints = ins.get("library_hints", [])[:5]
        metrics_expected = ins.get("metrics_expected", [])
        quality_gates = ins.get("quality_gates", {})
        items.append(
            PlanItem(
                insight_id=ins_id,
                applicable=applicable,
                reason=reason,
                bindings=bindings,
                instructions=instructions,
                library_hints=library_hints,
                metrics_expected=metrics_expected,
                quality_gates=quality_gates,
            )
        )
    return items


def main(profile_json: str, catalog_path: str) -> None:
    profile_dict = json.loads(profile_json)
    prof = Profile(**{**profile_dict, "columns": [type("C", (), c) for c in profile_dict["columns"]]})
    catalog = load_catalog(catalog_path)
    plan = make_plan(prof, catalog)
    print(json.dumps([asdict(p) for p in plan]))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--profile_json", required=True)
    ap.add_argument("--catalog", required=True)
    args = ap.parse_args()
    main(args.profile_json, args.catalog)
