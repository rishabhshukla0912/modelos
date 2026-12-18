"""LangGraph workflow scaffolding for ModelOS.

Simple supervisor that routes a task to one of the provider adapters.
Replace the rule-based router with an LLM later if desired.
"""

from typing import TypedDict

try:
    from langgraph.graph import StateGraph, START, END
    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False
    StateGraph = None  # type: ignore
    START = END = None  # type: ignore


class TaskState(TypedDict, total=False):
    task_id: str
    prompt: str
    preferred_provider: str | None
    selected_provider: str
    result: str
    error: str | None


def route_task(state: TaskState) -> TaskState:
    """Rule-based router. Prefer user choice; otherwise pick by keyword."""
    preferred = state.get("preferred_provider")
    prompt = (state.get("prompt") or "").lower()

    if preferred in ("openai", "anthropic", "xai"):
        selected = preferred
    elif "codex" in prompt or "openai" in prompt:
        selected = "openai"
    elif "claude" in prompt or "anthropic" in prompt:
        selected = "anthropic"
    elif "grok" in prompt or "xai" in prompt:
        selected = "xai"
    else:
        selected = "openai"

    return {**state, "selected_provider": selected}


def execute_via_adapter(state: TaskState) -> TaskState:
    """Placeholder execution node. Real version calls the matching adapter."""
    provider = state.get("selected_provider", "unknown")
    return {
        **state,
        "result": f"[scaffold] would run via {provider} adapter",
    }


def build_graph():
    if not HAS_LANGGRAPH:
        raise RuntimeError("langgraph not installed. pip install langgraph")

    graph = StateGraph(TaskState)
    graph.add_node("route", route_task)
    graph.add_node("execute", execute_via_adapter)

    graph.add_edge(START, "route")
    graph.add_edge("route", "execute")
    graph.add_edge("execute", END)

    return graph.compile()


async def run_task(prompt: str, preferred_provider: str | None = None) -> TaskState:
    if not HAS_LANGGRAPH:
        return {
            "prompt": prompt,
            "preferred_provider": preferred_provider,
            "selected_provider": preferred_provider or "openai",
            "result": "langgraph not installed — install to enable workflow",
        }
    app = build_graph()
    return await app.ainvoke({
        "prompt": prompt,
        "preferred_provider": preferred_provider,
    })
