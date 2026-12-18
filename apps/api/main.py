"""FastAPI application — integration layer + minimal UI."""

import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from storage.models import Base, AgentSession, AgentEventRecord
from providers.openai import CodexAdapter
from providers.anthropic import ClaudeAdapter
from providers.xai import GrokAdapter
from providers.base import AgentRequest
from engine.workflows import run_task, resume_task

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./modelos.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="ModelOS API",
    description="Local multi-model AI orchestration — integration layer",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ADAPTERS = {
    "openai": CodexAdapter(binary=os.getenv("CODEX_BIN", "codex")),
    "anthropic": ClaudeAdapter(binary=os.getenv("CLAUDE_BIN", "claude")),
    "xai": GrokAdapter(binary=os.getenv("GROK_BIN", "grok")),
}


class TaskRequest(BaseModel):
    prompt: str
    provider: str
    workspace: str = "."
    mode: str = "execute"


class WorkflowRequest(BaseModel):
    prompt: str
    preferred_provider: str | None = None
    workspace: str = "."
    approval_policy: str = "ask"


class ResumeRequest(BaseModel):
    approved: bool


@app.get("/", response_class=HTMLResponse)
async def root():
    return """
    <!DOCTYPE html>
    <html lang=\"en\">
    <head>
      <meta charset=\"utf-8\" />
      <title>ModelOS</title>
      <style>
        body { font-family: system-ui, sans-serif; max-width: 800px; margin: 2rem auto; padding: 0 1rem; }
        pre { background: #111; color: #0f0; padding: 1rem; border-radius: 6px; overflow: auto; }
        button { margin: 0.25rem; padding: 0.4rem 0.8rem; }
        input, select, textarea { width: 100%; margin: 0.3rem 0; padding: 0.4rem; }
      </style>
    </head>
    <body>
      <h1>ModelOS</h1>
      <p>Local multi-model orchestration (integration layer PoC)</p>
      <button onclick=\"loadProviders()\">Refresh providers</button>
      <pre id=\"providers\">Click refresh…</pre>
      <h3>Start a task</h3>
      <select id=\"provider\">
        <option value=\"openai\">OpenAI / Codex</option>
        <option value=\"anthropic\">Anthropic / Claude</option>
        <option value=\"xai\">xAI / Grok</option>
      </select>
      <textarea id=\"prompt\" rows=\"3\" placeholder=\"What should the agent do?\"></textarea>
      <button onclick=\"startTask()\">Start</button>
      <pre id=\"result\"></pre>
      <script>
        async function loadProviders() {
          const r = await fetch('/providers');
          document.getElementById('providers').textContent = JSON.stringify(await r.json(), null, 2);
        }
        async function startTask() {
          const body = {
            provider: document.getElementById('provider').value,
            prompt: document.getElementById('prompt').value || 'hello'
          };
          const r = await fetch('/tasks', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
          document.getElementById('result').textContent = JSON.stringify(await r.json(), null, 2);
        }
        loadProviders();
      </script>
    </body>
    </html>
    """


@app.get("/health")
async def health():
    return {"status": "ok", "service": "modelos-api"}


@app.get("/providers")
async def list_providers():
    results = {}
    for name, adapter in ADAPTERS.items():
        health_info = await adapter.health()
        auth_info = await adapter.authenticate()
        results[name] = {
            "health": health_info,
            "auth": auth_info,
            "capabilities": adapter.capabilities,
        }
    return results


@app.post("/workflows/run")
async def run_workflow(req: WorkflowRequest):
    """Start the LangGraph workflow. May return status=interrupted for approval."""
    try:
        result = await run_task(
            prompt=req.prompt,
            preferred_provider=req.preferred_provider,
            workspace=req.workspace,
            approval_policy=req.approval_policy,
        )
        state = result.get("state") or {}
        return {
            "status": result.get("status"),
            "thread_id": result.get("thread_id"),
            "task_id": state.get("task_id"),
            "selected_provider": state.get("selected_provider"),
            "session_id": state.get("session_id"),
            "worktree_path": state.get("worktree_path"),
            "approved": state.get("approved"),
            "approval_note": state.get("approval_note"),
            "result": state.get("result"),
            "error": state.get("error") or result.get("error"),
            "event_count": len(state.get("events") or []),
            "next": result.get("next"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/workflows/{thread_id}/resume")
async def resume_workflow(thread_id: str, req: ResumeRequest):
    """Resume an interrupted workflow with an approval decision."""
    try:
        result = await resume_task(thread_id, req.approved)
        state = result.get("state") or {}
        return {
            "status": result.get("status"),
            "thread_id": result.get("thread_id"),
            "task_id": state.get("task_id"),
            "selected_provider": state.get("selected_provider"),
            "session_id": state.get("session_id"),
            "worktree_path": state.get("worktree_path"),
            "approved": state.get("approved"),
            "approval_note": state.get("approval_note"),
            "result": state.get("result"),
            "error": state.get("error") or result.get("error"),
            "event_count": len(state.get("events") or []),
            "cleaned_up": state.get("cleaned_up"),
            "next": result.get("next"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/tasks")
async def start_task(req: TaskRequest):
    adapter = ADAPTERS.get(req.provider)
    if not adapter:
        raise HTTPException(status_code=400, detail=f"Unknown provider: {req.provider}")

    task_id = str(uuid.uuid4())
    request = AgentRequest(
        task_id=task_id,
        prompt=req.prompt,
        workspace=req.workspace,
        mode=req.mode,
    )
    session_id = await adapter.start(request)

    db = SessionLocal()
    try:
        db.add(AgentSession(
            session_id=session_id,
            provider=req.provider,
            task_id=task_id,
            status="started",
        ))
        db.commit()
    finally:
        db.close()

    return {"task_id": task_id, "session_id": session_id, "provider": req.provider}


@app.post("/tasks/{session_id}/interrupt")
async def interrupt_task(session_id: str):
    for adapter in ADAPTERS.values():
        await adapter.interrupt(session_id)
    return {"status": "interrupt_requested", "session_id": session_id}


@app.websocket("/ws/{session_id}")
async def websocket_events(websocket: WebSocket, session_id: str):
    await websocket.accept()
    provider = session_id.split("-", 1)[0] if "-" in session_id else None
    adapter = ADAPTERS.get(provider)
    if not adapter:
        await websocket.send_json({"event_type": "session.failed", "content": {"error": "unknown session"}})
        await websocket.close()
        return
    try:
        async for event in adapter.stream(session_id):
            await websocket.send_json({"event_type": event.event_type, "content": event.content})
            db = SessionLocal()
            try:
                db.add(AgentEventRecord(
                    session_id=session_id,
                    event_type=event.event_type,
                    content=event.content,
                ))
                db.commit()
            finally:
                db.close()
    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"event_type": "session.failed", "content": {"error": str(e)}})
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
