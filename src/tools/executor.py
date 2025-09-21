# ──────────────────────────────────────────────────────────────────────────────
# File: src/tools/executor.py
# Purpose: Centralized tool execution + enforcement of allowed tools per agent
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import Dict, Any, Iterable
import json
import importlib

from src.schemas.tools import tool_name_to_canonical_name, canonincal_name_to_path


class ToolExecutionError(Exception):
    pass


def execute_tool_call(tool_name: str, args: Dict[str, Any], allowed_tools: Iterable[str]) -> str:
    """Execute a tool by canonical name if allowed, returning a JSON string.

    Args:
        tool_name: Canonical name, e.g., "e2b.run_python" or "data.preview".
        args: JSON-serializable arguments for the function.
        allowed_tools: Iterable of allowed tool names for the current agent.

    Returns:
        A JSON string (tool output). The callee functions should return JSON-serializable
        objects; we serialize them here for consistency with the OpenAI Responses API.
    """
    if tool_name not in set(allowed_tools):
        return json.dumps({"error": f"Tool '{tool_name}' not permitted for this agent."})

    fq_path = canonincal_name_to_path(tool_name)  # tools.e2b.run_python etc.

    try:
        module_path, _, func_name = fq_path.rpartition(".")
        module = importlib.import_module(module_path)
        func = getattr(module, func_name)
    except Exception as e:
        return json.dumps({"error": f"Cannot resolve tool '{tool_name}': {e}"})

    try:
        result = func(**(args or {}))
    except TypeError as e:
        return json.dumps({"error": f"Bad arguments for '{tool_name}': {e}"})
    except Exception as e:
        return json.dumps({"error": f"Execution error in '{tool_name}': {e}"})

    try:
        return json.dumps(result)
    except Exception:
        # Last-resort: stringify if not JSON-serializable
        return json.dumps({"result": str(result)})
