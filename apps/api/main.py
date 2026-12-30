"""ModelOS local API.

Binds to localhost. Does not store provider credentials.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from pathlib import Path

# Load .env if present (python-dotenv is a dependency of pydantic-settings)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from engine.multi import run_team
from engine.routing import pick_provider
from engine.workflows import ADAPTERS, resume_task, run_task, stream_task
from observability.usage import record_usage, usage_summary
from providers.openai import CodexAdapter
from providers.anthropic import ClaudeAdapter
from providers.xai import GrokAdapter
from runtime.git import is_git_repo, rollback_worktree, worktree_diff
from storage.db import get_engine, session
from storage.models import AgentEventRecord, Project, RegisteredRepo, Turn, WorkflowRun

app = FastAPI(title="ModelOS", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

get_engine()


class RunBody(BaseModel):
    prompt: str
    preferred_provider: str | None = None
    workspace: str = "."
    approval_policy: str = "ask"
    project_id: str | None = None
    thread_id: str | None = None


class MultiBody(RunBody):
    providers: list[str] = Field(default_factory=lambda: ["openai", "anthropic", "xai"])


class ResumeBody(BaseModel):
    approved: bool


class ProjectBody(BaseModel):
    name: str
    instructions: str = ""


class ProjectPatch(BaseModel):
    name: str | None = None
    instructions: str | None = None


class RepoBody(BaseModel):
    path: str
    name: str | None = None


class HandoffBody(BaseModel):
    target: str
    prompt: str | None = None
    approval_policy: str = "ask"
    workspace: str = "."


def _brief(project_id: str | None) -> str:
    if not project_id:
        return ""
    with session() as db:
        project = db.get(Project, project_id)
        if not project:
            return ""
        turns = db.scalars(
            select(Turn).where(Turn.project_id == project_id).order_by(Turn.id.desc()).limit(6)
        ).all()
    lines = []
    if project.instructions.strip():
        lines.append(f"Instructions: {project.instructions.strip()}")
    for turn in reversed(turns):
        who = "operator" if turn.role == "operator" else (turn.provider or "agent")
        lines.append(f"{who}: {turn.text}")
    return "\n".join(lines)


def _add_turn(project_id, role, text, provider, thread_id) -> None:
    if not project_id or not text:
        return
    with session() as db:
        if db.get(Project, project_id) is None:
            return
        db.add(Turn(project_id=project_id, role=role, provider=provider, text=text, thread_id=thread_id))
        db.commit()


def _save_run(thread_id, body, status, provider, worktree, error, payload) -> None:
    with session() as db:
        row = db.get(WorkflowRun, thread_id)
        if row is None:
            row = WorkflowRun(thread_id=thread_id, prompt=body.prompt, created_at=datetime.utcnow())
            db.add(row)
        row.project_id = body.project_id
        row.provider = provider
        row.status = status
        row.worktree_path = worktree
        row.error = error
        row.payload = payload
        row.updated_at = datetime.utcnow()
        db.commit()


def _record_event(session_id: str, event_type: str, content: dict) -> None:
    with session() as db:
        db.add(AgentEventRecord(session_id=session_id, event_type=event_type, content=content))
        db.commit()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "modelos"}


@app.get("/providers")
async def providers() -> dict:
    cards = []
    for name, adapter in (
        ("openai", CodexAdapter(binary=os.getenv("CODEX_BIN", "codex"))),
        ("anthropic", ClaudeAdapter(binary=os.getenv("CLAUDE_BIN", "claude"))),
        ("xai", GrokAdapter(binary=os.getenv("GROK_BIN", "grok"))),
    ):
        cards.append({"id": name, "health": await adapter.health(), "auth": await adapter.authenticate(), "capabilities": adapter.capabilities})
    return {"providers": cards}


@app.post("/projects")
def create_project(body: ProjectBody) -> dict:
    project_id = uuid.uuid4().hex[:12]
    with session() as db:
        db.add(Project(id=project_id, name=body.name, instructions=body.instructions))
        db.commit()
    return {"id": project_id, "name": body.name, "instructions": body.instructions}


@app.get("/projects")
def list_projects() -> dict:
    with session() as db:
        rows = db.scalars(select(Project).order_by(Project.created_at)).all()
    return {"projects": [{"id": row.id, "name": row.name, "instructions": row.instructions} for row in rows]}


@app.get("/projects/{project_id}")
def get_project(project_id: str) -> dict:
    with session() as db:
        row = db.get(Project, project_id)
        if row is None:
            raise HTTPException(404, "project not found")
        turns = db.scalars(select(Turn).where(Turn.project_id == project_id).order_by(Turn.id)).all()
    return {"id": row.id, "name": row.name, "instructions": row.instructions, "turns": [{"id": t.id, "role": t.role, "provider": t.provider, "text": t.text, "thread_id": t.thread_id} for t in turns]}


@app.patch("/projects/{project_id}")
def patch_project(project_id: str, body: ProjectPatch) -> dict:
    with session() as db:
        row = db.get(Project, project_id)
        if row is None:
            raise HTTPException(404, "project not found")
        if body.name is not None:
            row.name = body.name
        if body.instructions is not None:
            row.instructions = body.instructions
        db.commit()
        return {"id": row.id, "name": row.name, "instructions": row.instructions}


@app.post("/repos")
async def register_repo(body: RepoBody) -> dict:
    path = str(Path(body.path).expanduser().resolve())
    if not await is_git_repo(path):
        raise HTTPException(400, "path is not a git repository")
    name = body.name or Path(path).name
    with session() as db:
        existing = db.scalar(select(RegisteredRepo).where(RegisteredRepo.path == path))
        if existing is None:
            existing = RegisteredRepo(path=path, name=name)
            db.add(existing)
            db.commit()
            db.refresh(existing)
        return {"id": existing.id, "path": existing.path, "name": existing.name}


@app.get("/repos")
def list_repos() -> dict:
    with session() as db:
        rows = db.scalars(select(RegisteredRepo).order_by(RegisteredRepo.id)).all()
    return {"repos": [{"id": row.id, "path": row.path, "name": row.name} for row in rows]}


@app.post("/workflows/run")
async def workflows_run(body: RunBody):
    cards = (await providers())["providers"]
    catalog = {card["id"]: card for card in cards}
    selected = pick_provider(body.prompt, body.preferred_provider, catalog)
    thread_id = body.thread_id or uuid.uuid4().hex
    brief = _brief(body.project_id)
    prompt = body.prompt if not brief else f"{brief}\n\nTask: {body.prompt}"
    _add_turn(body.project_id, "operator", body.prompt, None, thread_id)

    async def generate():
        yield _sse("workflow.started", {"thread_id": thread_id, "provider": selected})
        if brief:
            yield _sse("context.assembled", {"thread_id": thread_id, "context": brief})
        _record_event(thread_id, "workflow.started", {"provider": selected})
        try:
            async for event in stream_task(prompt, preferred_provider=selected, workspace=body.workspace, approval_policy=body.approval_policy, thread_id=thread_id):
                _record_event(thread_id, event.get("type", "event"), event.get("data") or {})
                yield _sse(event.get("type", "event"), event.get("data") or {})
                if event.get("type") == "workflow.finished":
                    data = event.get("data") or {}
                    values = data.get("values") or {}
                    status = data.get("status") or "completed"
                    if values.get("error") and values.get("error") != "rejected":
                        status = "failed"
                    _save_run(thread_id, body, status, selected, values.get("worktree_path"), values.get("error"), values)
                    record_usage(thread_id, selected, values.get("session_id"), values.get("usage"))
                    _add_turn(body.project_id, "agent", str(values.get("result") or status)[:500], selected, thread_id)
        except Exception as exc:
            _save_run(thread_id, body, "failed", selected, None, str(exc), {})
            yield _sse("workflow.error", {"thread_id": thread_id, "error": str(exc)})

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.post("/workflows/multi")
async def workflows_multi(body: MultiBody):
    thread_id = body.thread_id or uuid.uuid4().hex
    instructions = ""
    if body.project_id:
        with session() as db:
            project = db.get(Project, body.project_id)
            instructions = project.instructions if project else ""
    _add_turn(body.project_id, "operator", body.prompt, None, thread_id)

    async def generate():
        yield _sse("workflow.started", {"thread_id": thread_id, "providers": body.providers, "mode": "team"})
        result = await run_team(body.prompt, body.providers, workspace=body.workspace, approval_policy=body.approval_policy, instructions=instructions, thread_id=thread_id)
        for step in result["steps"]:
            yield _sse("team.step", {"provider": step["provider"], "attempts": step["attempts"], "status": step["result"].get("status")})
        _save_run(thread_id, body, result["status"], ",".join(body.providers), None, None, {"steps": len(result["steps"])})
        yield _sse("workflow.finished", result)

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/workflows/{thread_id}")
def workflow_status(thread_id: str) -> dict:
    with session() as db:
        row = db.get(WorkflowRun, thread_id)
        if row is None:
            raise HTTPException(404, "run not found")
        events = db.scalars(select(AgentEventRecord).where(AgentEventRecord.session_id == thread_id).order_by(AgentEventRecord.id)).all()
    return {"thread_id": row.thread_id, "status": row.status, "provider": row.provider, "worktree_path": row.worktree_path, "error": row.error, "events": [{"type": e.event_type, "content": e.content} for e in events]}


@app.post("/workflows/{thread_id}/resume")
async def workflow_resume(thread_id: str, body: ResumeBody) -> dict:
    result = await resume_task(thread_id, body.approved)
    with session() as db:
        row = db.get(WorkflowRun, thread_id)
        if row is not None:
            row.status = result.get("status") or row.status
            row.updated_at = datetime.utcnow()
            db.commit()
    return result


@app.post("/workflows/{thread_id}/interrupt")
async def workflow_interrupt(thread_id: str) -> dict:
    with session() as db:
        row = db.get(WorkflowRun, thread_id)
        if row is None:
            raise HTTPException(404, "run not found")
        provider = row.provider
        row.status = "interrupted"
        row.updated_at = datetime.utcnow()
        db.commit()
    adapter = ADAPTERS.get(provider or "")
    if adapter is not None:
        # Processes are keyed by short session id (e.g. codex-<thread[:8]>)
        short = thread_id[:8]
        session_key = f"{(provider or 'codex')[:5]}-{short}"
        await adapter.interrupt(session_key)
        # Also try the raw thread_id in case the adapter used it
        await adapter.interrupt(thread_id)
    return {"thread_id": thread_id, "status": "interrupted"}


@app.post("/workflows/{thread_id}/recover")
async def workflow_recover(thread_id: str) -> dict:
    with session() as db:
        row = db.get(WorkflowRun, thread_id)
        if row is None:
            raise HTTPException(404, "run not found")
        if row.status not in ("failed", "interrupted"):
            raise HTTPException(409, "run is not recoverable")
        prompt, provider, workspace = row.prompt, row.provider, row.worktree_path or "."
    result = await run_task(prompt, preferred_provider=provider or None, workspace=workspace, thread_id=f"{thread_id}-recover")
    return {"recovered_from": thread_id, "result": result}


@app.get("/worktrees/{thread_id}/files")
def worktree_files(thread_id: str) -> dict:
    path = _worktree(thread_id)
    if not path or not Path(path).is_dir():
        return {"files": []}
    root = Path(path)
    files = [str(item.relative_to(root)) for item in root.rglob("*") if item.is_file() and ".git" not in item.parts]
    return {"files": files[:200]}


@app.get("/worktrees/{thread_id}/file")
def worktree_file(thread_id: str, path: str) -> dict:
    root = _worktree(thread_id)
    if not root:
        raise HTTPException(404, "no worktree")
    root_path = Path(root).resolve()
    target = (root_path / path).resolve()
    try:
        target.relative_to(root_path)
    except ValueError:
        raise HTTPException(400, "path escapes worktree")
    if not target.is_file():
        raise HTTPException(404, "file not found")
    return {"path": path, "content": target.read_text(errors="replace")}


@app.get("/worktrees/{thread_id}/diff")
async def worktree_side_by_side(thread_id: str) -> dict:
    path = _worktree(thread_id)
    if not path or not Path(path).is_dir():
        raise HTTPException(404, "worktree not found")
    return await worktree_diff(path)


@app.post("/worktrees/{thread_id}/rollback")
async def worktree_rollback(thread_id: str) -> dict:
    path = _worktree(thread_id)
    if not path or not Path(path).is_dir():
        raise HTTPException(404, "worktree not found")
    return await rollback_worktree(path)


@app.get("/usage")
def usage() -> dict:
    return usage_summary()


@app.post("/projects/{project_id}/handoff")
async def handoff(project_id: str, body: HandoffBody):
    with session() as db:
        if db.get(Project, project_id) is None:
            raise HTTPException(404, "project not found")
    prompt = body.prompt or "Continue in this project. Do not rewrite paths already handled."
    return await workflows_run(RunBody(prompt=prompt, preferred_provider=body.target, workspace=body.workspace, approval_policy=body.approval_policy, project_id=project_id))


def _worktree(thread_id: str):
    with session() as db:
        row = db.get(WorkflowRun, thread_id)
        return row.worktree_path if row else None


def _sse(event_type: str, data: dict) -> str:
    return f"data: {json.dumps({'type': event_type, 'data': _jsonable(data)})}\n\n"


def _jsonable(value):
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value
