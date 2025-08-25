import os
from typing import Annotated, Literal, Optional

from dotenv import load_dotenv
from typing_extensions import TypedDict

from langchain_tavily import TavilySearch
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt
from langchain.chat_models import init_chat_model
from langchain_core.messages import AnyMessage

# ------------------------------
# Setup
# ------------------------------
load_dotenv()
llm = init_chat_model("openai:gpt-4.1")


# ------------------------------
# State
# ------------------------------
class GraphState(TypedDict, total=False):
    # Running conversation history for all agents
    messages: Annotated[list[AnyMessage], add_messages]  # typed messages

    # Planner creates/updates this textual plan
    plan: str

    # Research counters and guardrails
    search_count: int
    max_searches: int

    # Optional flag the researcher can set
    research_complete: bool


# ------------------------------
# Tools
# ------------------------------
@tool
def human_assistance(query: str) -> str:
    """Ask the user for clarification or missing details. Use when the question is ambiguous or underspecified."""
    human_response = interrupt({"query": query})
    return human_response["data"]

# Give the Tavily tool a stable, explicit name so we can count usages reliably
web_search = TavilySearch(name="web_search", max_results=3)

# Separate tool nodes so we can control which agent can call what
planner_tool_node = ToolNode(tools=[human_assistance])
research_tool_node = ToolNode(tools=[web_search])


# ------------------------------
# Agent: Planner
# ------------------------------
planner_system = (
    "You are the Planner. Read the user's question about retrieving and summarising a news item. "
    "Devise a short plan for how the Researcher should find the answer. "
    "If the question is ambiguous or missing details, call the `human_assistance` tool to ask a single, concise clarification. "
    "Plan should be specific: which entities, date range, league/outlet, and what the final answer must include. "
    "Output your plan in 1-3 bullet points, then end. Do not perform research yourself."
)

planner_llm = init_chat_model("openai:gpt-4.1").bind_tools([human_assistance])


def planner(state: GraphState):
    msgs = [{"role": "system", "content": planner_system}] + state["messages"]
    message = planner_llm.invoke(msgs)
    # At most one tool call per turn
    assert len(getattr(message, "tool_calls", []) or []) <= 1

    # Keep the plan in state when it is a normal message
    updates: GraphState = {"messages": [message]}
    if not getattr(message, "tool_calls", None):
        # Save the most recent plan text for downstream agents
        updates["plan"] = message.content
    return updates


def planner_router(state: GraphState) -> Literal["planner_tools", "research"]:
    last = state["messages"][-1]
    tool_calls = getattr(last, "tool_calls", []) or []
    return "planner_tools" if tool_calls else "research"


# ------------------------------
# Agent: Researcher
# ------------------------------
research_system = (
    "You are the Researcher. Follow the Planner's plan strictly. "
    "Use the `web_search` tool to iteratively search and refine until you have authoritative sources. "
    "Prefer primary sources such as official league websites, governing bodies, or the original publisher. "
    "Keep each step short: propose the next search query or, if satisfied, summarise what you found for the Answerer. "
    "Do not ask the user questions. If the search limit is reached, summarise the best findings so far and state uncertainties."
)

research_llm = init_chat_model("openai:gpt-4.1").bind_tools([web_search])


def research(state: GraphState):
    max_searches = state.get("max_searches", 3)
    remaining = max_searches - int(state.get("search_count", 0))

    guard = (
        f"Searches remaining: {remaining}. If 0, do not call tools. "
        "When you decide you have enough, write a compact research summary for the Answerer."
    )
    plan_text = state.get("plan", "")

    msgs = [
        {"role": "system", "content": research_system + "\n\n" + guard},
        {"role": "system", "content": f"Plan:\n{plan_text}"},
        *state["messages"],
    ]
    message = research_llm.invoke(msgs)
    assert len(getattr(message, "tool_calls", []) or []) <= 1
    return {"messages": [message]}


def research_router(state: GraphState) -> Literal["research_tools", "answerer"]:
    max_searches = state.get("max_searches", 3)
    used = int(state.get("search_count", 0))

    last = state["messages"][-1]
    tool_calls = getattr(last, "tool_calls", None) or []

    # NB: tool_calls are dict-like; match by name
    wants_web = any(
        (tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)) == web_search.name
        for tc in tool_calls
    )
    if tool_calls and wants_web and used < max_searches:
        return "research_tools"
    return "answerer"


def after_search(state: GraphState):
    # Increment the count after a successful tool execution
    current = int(state.get("search_count", 0))
    return {"search_count": current + 1}


# ------------------------------
# Agent: Answerer
# ------------------------------
answerer_system = (
    "You are the Answerer. Using the research messages above, produce a short, succinct answer in Australian English. "
    "If the user asked for a score or a specific fact, lead with that. "
    "Then on a new line, provide the primary source URL and, if known, the date of the information. "
    "Format: <answer>\n<url> - <date>. If date unknown, omit it. Keep it factual and neutral."
)

answerer_llm = init_chat_model("openai:gpt-4.1")


def answerer(state: GraphState):
    msgs = [{"role": "system", "content": answerer_system}]

    plan = state.get("plan")
    if plan:
        msgs.append({"role": "system", "content": f"Plan for context:\n{plan}"})

    msgs.extend(state["messages"])  # include planner and researcher turns, plus tool outputs
    message = answerer_llm.invoke(msgs)
    return {"messages": [message]}


# ------------------------------
# Build Graph
# ------------------------------
workflow = StateGraph(GraphState)

workflow.add_node("planner", planner)
workflow.add_node("planner_tools", planner_tool_node)
workflow.add_node("research", research)
workflow.add_node("research_tools", research_tool_node)
workflow.add_node("after_search", after_search)
workflow.add_node("answerer", answerer)

# Start with planning
workflow.add_edge(START, "planner")
workflow.add_conditional_edges("planner", planner_router, {"planner_tools": "planner_tools", "research": "research"})
workflow.add_edge("planner_tools", "planner")  # loop until plan finalised

# Research loop with bounded tool calls
workflow.add_conditional_edges("research", research_router, {"research_tools": "research_tools", "answerer": "answerer"})
workflow.add_edge("research_tools", "after_search")
workflow.add_edge("after_search", "research")

# Finish
workflow.add_edge("answerer", END)

# Compile with in-memory checkpointing so the `human_assistance` interrupt can be resumed
memory = InMemorySaver()
graph = workflow.compile(checkpointer=memory)
