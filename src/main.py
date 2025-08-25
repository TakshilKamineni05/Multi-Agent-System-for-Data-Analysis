# run_graph.py
import importlib
import sys


import importlib
from typing import Any, Iterable

from langgraph.types import Command

def _render_content(content: Any) -> str:
    # gpt-4.1 often returns a list of content parts
    if isinstance(content, list):
        texts = [part.get("text", "") for part in content if isinstance(part, dict)]
        return "\n".join([t for t in texts if t])
    return str(content)

def _print_events(events: Iterable[dict]):
    for ev in events:
        msgs = ev.get("messages")
        if not msgs:
            continue
        msg = msgs[-1]
        mtype = getattr(msg, "type", None) or getattr(msg, "_type", None)
        if mtype == "ai":
            print("Bot:", _render_content(getattr(msg, "content", "")))

def run_graph(module_name: str, thread_id: str | None = None):
    mod = importlib.import_module(module_name)
    if not hasattr(mod, "graph"):
        raise ValueError(f"Module {module_name!r} does not define a 'graph' object")
    graph = mod.graph

    print("Chatbot ready. Type 'exit' to quit.\n")
    config = {"configurable": {"thread_id": thread_id or "default"}}

    while True:
        user_input = input("Question: ")
        if user_input.strip().lower() in {"exit", "quit"}:
            print("Exiting.")
            break

        # Send only the delta; the checkpointer loads prior state for this thread
        events = graph.stream({"messages": [{"role": "user", "content": user_input}]},
                              config, stream_mode="values")
        _print_events(events)

        # Handle human-in-the-loop interrupts until none remain
        while True:
            snap = graph.get_state(config)  # inspect current checkpoint
            # If .next is non-empty, the graph is paused at that node
            if not getattr(snap, "next", None):
                break

            # Try to surface a helpful prompt from the last tool call (generic)
            prompt = "The agent needs your input."
            msgs = snap.values.get("messages", [])
            for m in reversed(msgs):
                if getattr(m, "type", "") == "ai" and getattr(m, "tool_calls", None):
                    tc = m.tool_calls[-1]
                    args = (tc.get("args", {}) if isinstance(tc, dict)
                            else getattr(tc, "args", {}) or {})
                    prompt = args.get("query") or str(args) or prompt
                    break

            print(f"[Needs input] {prompt}")
            human = input("> ").strip()

            # Resume from the interrupt with your response
            cmd = Command(resume={"data": human})
            events = graph.stream(cmd, config, stream_mode="values")
            _print_events(events)


if __name__ == "__main__":
    # if len(sys.argv) < 2:
    #     print("Usage: python run_graph.py <module_name> [thread_id]")
    #     sys.exit(1)
    # thread_id = sys.argv[2] if len(sys.argv) >= 3 else None
    run_graph("src.example")
