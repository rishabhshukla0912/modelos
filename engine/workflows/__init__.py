"""LangGraph workflow for ModelOS.

Supervisor routes a task, optionally creates a Git worktree for isolation,
runs an approval gate, then the execute node launches the matching provider adapter.
"""

import os
import uuid
from typing import TypedDict

try:
    from langgraph.graph import StateGraph, START, END
    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False
    StateGraph = None  # type: ignore
    START = END = None  # type: ignore

from providers.base import AgentRequest
from providers.openai import CodexAdapter
from providers.anthropic import ClaudeAdapter
from providers.xai import GrokAdapter
from runtime.git import is_git_repo, create_worktree


class TaskState(TypedDict, total=False):
    task_id: str
    prompt: str
    workspace: str
    preferred_provider: str | None
    approval_policy: str
    selected_provider: str
    session_id: str
    worktree_path: str | None
    approved: bool
    approval_note: str | None
    result: str
    events: list[dict]
    error: str | None


ADAPTERS = {
    "openai": CodexAdapter(),
    "anthropic": ClaudeAdapter(),
    "xai": GrokAdapter(),
}


def route_task(state: TaskState) -> TaskState:
    """Rule-based router. Prefer explicit choice; fall back to keyword."""
    preferred = state.get("preferred_provider")
    prompt = (state.get("prompt") or "").lower()

    if preferred in ADAPTERS:
        selected = preferred
    elif "codex" in prompt or "openai" in prompt:
        selected = "openai"
    elif "claude" in prompt or "anthropic" in prompt:
        selected = "anthropic"
    elif "grok" in prompt or "xai" in prompt:
        selected = "xai"
    else:
        selected = "openai"

    return {**state, "selected_provider": selected, "task_id": state.get("task_id") or str(uuid.uuid4())}


async def prepare_workspace(state: TaskState) -> TaskState:
    """If workspace is a git repo, create an isolated worktree for this task."""
    workspace = state.get("workspace") or "."
    task_id = state.get("task_id") or "task"
    short = task_id[:8]

    if not await is_git_repo(workspace):
        return {**state, "worktree_path": None}

    worktrees_root = os.path.join(workspace, ".modelos", "worktrees")
    os.makedirs(worktrees_root, exist_ok=True)
    worktree_path = os.path.join(worktrees_root, f"wt-{short}")

    if os.path.exists(worktree_path):
        worktree_path = os.path.join(worktrees_root, f"wt-{short}-{uuid.uuid4().hex[:4]}")

    result = await create_worktree(workspace, worktree_path, branch=f"modelos/{short}")
    if result.get("ok"):
        return {**state, "worktree_path": worktree_path, "workspace": worktree_path}
    else:
        return {**state, "worktree_path": None, "error": result.get("stderr") or "worktree failed"}


async def approval_gate(state: TaskState) -> TaskState:
    """Approval gate.

    - policy "auto" or "full": auto-approve
    - policy "ask" or missing: mark as needing approval (currently proceeds with note;
      replace with LangGraph interrupt() for real pause + human resume)
    """
    policy = (state.get("approval_policy") or "ask").lower()
    if policy in ("auto", "full"):
        return {**state, "approved": True, "approval_note": "auto-approved by policy"}
    return {
        **state,
        "approved": False,
        "approval_note": "approval requested (stub — proceeding for PoC; wire interrupt for real pause)",
    }


async def execute_via_adapter(state: TaskState) -> TaskState:
    """Launch the selected provider adapter and collect events into a result."""
    provider_name = state.get("selected_provider")
    adapter = ADAPTERS.get(provider_name or "")
    if not adapter:
        return {**state, "error": f"unknown provider: {provider_name}", "result": ""}

    workspace = state.get("worktree_path") or state.get("workspace") or "."

    request = AgentRequest(
        task_id=state["task_id"],
        prompt=state.get("prompt") or "",
        workspace=workspace,
        mode="execute",
        approval_policy=state.get("approval_policy") or "ask",
    )

    try:
        session_id = await adapter.start(request)
        events: list[dict] = []
        final_text: list[str] = []

        async for event in adapter.stream(session_id):
            events.append({"event_type": event.event_type, "content": event.content})
            text = (event.content or {}).get("text") or (event.content or {}).get("result")
            if isinstance(text, str):
                final_text.append(text)

        result = "\n".join(final_text).strip() or "[no text result]"
        return {
            **state,
            "session_id": session_id,
            "events": events,
            "result": result,
            "error": None,
        }
    except Exception as e:
        return {**state, "error": str(e), "result": ""}


def build_graph():
    if not HAS_LANGGRAPH:
        raise RuntimeError("langgraph not installed. pip install langgraph")

    graph = StateGraph(TaskState)
    graph.add_node("route", route_task)
    graph.add_node("prepare_workspace", prepare_workspace)
    graph.add_node("approval_gate", approval_gate)
    graph.add_node("execute", execute_via_adapter)

    graph.add_edge(START, "route")
    graph.add_edge("route", "prepare_workspace")
    graph.add_edge("prepare_workspace", "approval_gate")
    graph.add_edge("approval_gate", "execute")
    graph.add_edge("execute", END)

    return graph.compile()


async def run_task(
    prompt: str,
    preferred_provider: str | None = None,
    workspace: str = ".",
    approval_policy: str = "ask",
) -> TaskState:
    """Convenience runner. Returns the final TaskState."""
    if not HAS_LANGGRAPH:
        return {
            "prompt": prompt,
            "preferred_provider": preferred_provider,
            "selected_provider": preferred_provider or "openai",
            "result": "langgraph not installed — install to enable workflow",
            "error": "langgraph missing",
        }

    app = build_graph()
    return await app.ainvoke({
        "prompt": prompt,
        "preferred_provider": preferred_provider,
        "workspace": workspace,
        "approval_policy": approval_policy,
    })
