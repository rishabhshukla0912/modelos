"""LangGraph workflow for ModelOS — richer typed events."""

import os
import uuid
from typing import TypedDict

try:
    from langgraph.graph import StateGraph, START, END
    from langgraph.types import interrupt, Command
    from langgraph.checkpoint.sqlite import SqliteSaver
    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False
    StateGraph = START = END = interrupt = Command = SqliteSaver = None  # type: ignore

from providers.base import AgentRequest
from providers.openai import CodexAdapter
from providers.anthropic import ClaudeAdapter
from providers.xai import GrokAdapter
from runtime.git import is_git_repo, create_worktree, remove_worktree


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
    usage: dict
    error: str | None
    cleaned_up: bool


ADAPTERS = {
    "openai": CodexAdapter(),
    "anthropic": ClaudeAdapter(),
    "xai": GrokAdapter(),
}


def route_task(state: TaskState) -> TaskState:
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
    return {**state, "worktree_path": None, "error": result.get("stderr") or "worktree failed"}


async def approval_gate(state: TaskState) -> TaskState:
    policy = (state.get("approval_policy") or "ask").lower()
    if policy in ("auto", "full"):
        return {**state, "approved": True, "approval_note": "auto-approved by policy"}
    if HAS_LANGGRAPH and interrupt is not None:
        decision = interrupt({
            "type": "approval_required",
            "task_id": state.get("task_id"),
            "prompt": state.get("prompt"),
            "provider": state.get("selected_provider"),
            "worktree": state.get("worktree_path"),
        })
        approved = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
        note = "approved by human" if approved else "rejected by human"
        return {**state, "approved": approved, "approval_note": note}
    return {**state, "approved": False, "approval_note": "approval requested (interrupt unavailable)"}


async def execute_via_adapter(state: TaskState) -> TaskState:
    if state.get("approved") is False:
        return {**state, "result": "[skipped — not approved]", "error": "rejected"}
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
        usage = {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None, "source": "unavailable"}
        async for event in adapter.stream(session_id):
            content = event.content or {}
            events.append({"event_type": event.event_type, "content": content})
            text = content.get("text") or content.get("result")
            if isinstance(text, str):
                final_text.append(text)
            u = content.get("usage") or content.get("token_usage") or content
            if isinstance(u, dict):
                if u.get("prompt_tokens") or u.get("input_tokens"):
                    usage["prompt_tokens"] = u.get("prompt_tokens") or u.get("input_tokens")
                    usage["source"] = "event"
                if u.get("completion_tokens") or u.get("output_tokens"):
                    usage["completion_tokens"] = u.get("completion_tokens") or u.get("output_tokens")
                    usage["source"] = "event"
                if u.get("total_tokens"):
                    usage["total_tokens"] = u.get("total_tokens")
                    usage["source"] = "event"
        result = "\n".join(final_text).strip() or "[no text result]"
        return {**state, "session_id": session_id, "events": events, "result": result, "usage": usage, "error": None}
    except Exception as e:
        return {**state, "error": str(e), "result": ""}


async def cleanup_workspace(state: TaskState) -> TaskState:
    worktree = state.get("worktree_path")
    if not worktree:
        return {**state, "cleaned_up": True}
    repo_root = worktree.split("/.modelos/worktrees/")[0] if "/.modelos/worktrees/" in worktree else None
    if repo_root and await is_git_repo(repo_root):
        result = await remove_worktree(repo_root, worktree, force=True)
        return {**state, "cleaned_up": result.get("ok", False)}
    return {**state, "cleaned_up": False}


def build_graph(checkpointer=None):
    if not HAS_LANGGRAPH:
        raise RuntimeError("langgraph not installed")
    graph = StateGraph(TaskState)
    graph.add_node("route", route_task)
    graph.add_node("prepare_workspace", prepare_workspace)
    graph.add_node("approval_gate", approval_gate)
    graph.add_node("execute", execute_via_adapter)
    graph.add_node("cleanup", cleanup_workspace)
    graph.add_edge(START, "route")
    graph.add_edge("route", "prepare_workspace")
    graph.add_edge("prepare_workspace", "approval_gate")
    graph.add_edge("approval_gate", "execute")
    graph.add_edge("execute", "cleanup")
    graph.add_edge("cleanup", END)
    return graph.compile(checkpointer=checkpointer)


_CHECKPOINT_DB = os.getenv("MODELOS_CHECKPOINT_DB", "./modelos_checkpoints.db")
_CHECKPOINTER = None
_APP = None

if HAS_LANGGRAPH and SqliteSaver is not None:
    import sqlite3
    _conn = sqlite3.connect(_CHECKPOINT_DB, check_same_thread=False)
    _CHECKPOINTER = SqliteSaver(_conn)
    _APP = build_graph(_CHECKPOINTER)


async def stream_task(
    prompt: str,
    preferred_provider: str | None = None,
    workspace: str = ".",
    approval_policy: str = "ask",
    thread_id: str | None = None,
):
    """Yields richer typed events: workflow.started, node.<name>, workflow.finished, workflow.error."""
    if not HAS_LANGGRAPH or _APP is None:
        yield {"type": "workflow.error", "data": {"error": "langgraph not installed"}}
        return
    tid = thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": tid}}
    yield {"type": "workflow.started", "data": {"thread_id": tid, "prompt": prompt, "policy": approval_policy}}
    try:
        async for event in _APP.astream(
            {"prompt": prompt, "preferred_provider": preferred_provider, "workspace": workspace, "approval_policy": approval_policy},
            config=config,
            stream_mode="updates",
        ):
            node = next(iter(event.keys())) if isinstance(event, dict) and event else "unknown"
            payload = event.get(node) if isinstance(event, dict) else event
            yield {"type": f"node.{node}", "data": {"thread_id": tid, "node": node, "payload": payload}}
        snapshot = await _APP.aget_state(config)
        interrupted = bool(snapshot.next)
        yield {
            "type": "workflow.finished",
            "data": {
                "thread_id": tid,
                "status": "interrupted" if interrupted else "completed",
                "next": list(snapshot.next) if interrupted else [],
                "values": snapshot.values,
            },
        }
    except Exception as e:
        yield {"type": "workflow.error", "data": {"thread_id": tid, "error": str(e)}}


async def run_task(
    prompt: str,
    preferred_provider: str | None = None,
    workspace: str = ".",
    approval_policy: str = "ask",
    thread_id: str | None = None,
) -> dict:
    if not HAS_LANGGRAPH or _APP is None:
        return {"status": "error", "error": "langgraph not installed"}
    tid = thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": tid}}
    result = await _APP.ainvoke(
        {"prompt": prompt, "preferred_provider": preferred_provider, "workspace": workspace, "approval_policy": approval_policy},
        config=config,
    )
    snapshot = await _APP.aget_state(config)
    interrupted = bool(snapshot.next)
    return {
        "status": "interrupted" if interrupted else "completed",
        "thread_id": tid,
        "state": result,
        "next": list(snapshot.next) if interrupted else [],
    }


async def resume_task(thread_id: str, approved: bool) -> dict:
    if not HAS_LANGGRAPH or _APP is None or Command is None:
        return {"status": "error", "error": "langgraph not available"}
    config = {"configurable": {"thread_id": thread_id}}
    result = await _APP.ainvoke(Command(resume={"approved": approved}), config=config)
    snapshot = await _APP.aget_state(config)
    interrupted = bool(snapshot.next)
    return {
        "status": "interrupted" if interrupted else "completed",
        "thread_id": thread_id,
        "state": result,
        "next": list(snapshot.next) if interrupted else [],
    }
