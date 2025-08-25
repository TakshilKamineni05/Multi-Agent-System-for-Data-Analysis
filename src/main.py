# run_graph.py
import importlib
import sys

def run_graph(module_name: str, thread_id: str = None):
    mod = importlib.import_module(module_name)
    if not hasattr(mod, "graph"):
        raise ValueError(f"Module {module_name} does not define a 'graph' object")
    graph = mod.graph

    print("Chatbot ready. Type 'exit' to quit.\n")
    thread_id = thread_id or "default"
    config = {"configurable": {"thread_id": thread_id}}

    state = {"messages": []}

    while True:
        user_input = input("You: ")
        if user_input.strip().lower() in {"exit", "quit"}:
            print("Exiting.")
            break

        state["messages"].append({"role": "user", "content": user_input})

        result = graph.invoke(state, config)
        state = result

        last = state["messages"][-1]
        if last.type == "ai":
            print("Bot:", last.content)
        else:
            print("Bot (unexpected message structure):", last)

if __name__ == "__main__":
    # if len(sys.argv) < 2:
    #     print("Usage: python run_graph.py <module_name> [thread_id]")
    #     sys.exit(1)
    # thread_id = sys.argv[2] if len(sys.argv) >= 3 else None
    run_graph("src.example")
