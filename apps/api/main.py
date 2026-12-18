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

from storage.models import Base, AgentSession, AgentEventRecord, UsageLedger
from providers.openai import CodexAdapter
from providers.anthropic import ClaudeAdapter
from providers.xai import GrokAdapter
from providers.base import AgentRequest
from engine.workflows import run_task, resume_task, _APP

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


def _record_usage(state: dict, status: str) -> None:
    """Best-effort usage ledger entry. Metrics stay null when unavailable."""
    task_id = state.get("task_id")
    provider = state.get("selected_provider")
    if not task_id or not provider:
        return
    db = SessionLocal()
    try:
        db.add(UsageLedger(
            task_id=task_id,
            provider=provider,
            session_id=state.get("session_id"),
            source="workflow",
            metadata_={"status": status, "event_count": len(state.get("events") or [])},
        ))
        db.commit()
    finally:
        db.close()


@app.get("/", response_class=HTMLResponse)
async def root():
    return """
    <!DOCTYPE html>
    <html lang=\"en\">
    <head>
      <meta charset=\"utf-8\" />
      <title>ModelOS</title>
      <style>
        body { font-family: system-ui, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; }
        pre { background: #111; color: #0f0; padding: 1rem; border-radius: 6px; overflow: auto; max-height: 400px; }
        button { margin: 0.25rem; padding: 0.4rem 0.8rem; }
        input, select, textarea { width: 100%; margin: 0.3rem 0; padding: 0.4rem; }
      </style>
    </head>
    <body>
      <h1>ModelOS</h1>
      <p>Local multi-model orchestration</p>
      <button onclick=\"loadProviders()\">Refresh providers</button>
      <pre id=\"providers\">Click refresh…</pre>
      <h3>Run workflow (with approval)</h3>
      <select id=\"provider\">
        <option value=\"\">auto / preferred</option>
        <option value=\"openai\">OpenAI / Codex</option>
        <option value=\"anthropic\">Anthropic / Claude</option>
        <option value=\"xai\">xAI / Grok</option>
      </select>
      <select id=\"policy\">
        <option value=\"ask\">ask (interrupt)</option>
        <option value=\"auto\">auto</option>
        <option value=\"full\">full</option>
      </select>
      <textarea id=\"prompt\" rows=\"3\" placeholder=\"What should the agent do?\"></textarea>
      <button onclick=\"runWorkflow()\">Run workflow</button>
      <pre id=\"result\"></pre>
      <div id=\"approval\" style=\"display:none; margin: 1rem 0; padding: 0.5rem; border: 1px solid #555;\">
        <strong>Approval required</strong>
        <div id=\"approval-info\"></div>
        <button onclick=\"resume(true)\">Approve</button>
        <button onclick=\"resume(false)\">Reject</button>
      </div>
      <h3>Usage ledger</h3>
      <button onclick=\"loadUsage()\">Refresh usage</button>
      <pre id=\"usage\">…</pre>
      <script>
        let currentThread = null;
        async function loadProviders() {
          const r = await fetch('/providers');
          document.getElementById('providers').textContent = JSON.stringify(await r.json(), null, 2);
        }
        async function loadUsage() {
          const r = await fetch('/usage');
          document.getElementById('usage').textContent = JSON.stringify(await r.json(), null, 2);
        }
        async function runWorkflow() {
          const body = {
            prompt: document.getElementById('prompt').value || 'hello',
            preferred_provider: document.getElementById('provider').value || null,
            approval_policy: document.getElementById('policy').value,
          };
          const r = await fetch('/workflows/run', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
          const data = await r.json();
          document.getElementById('result').textContent = JSON.stringify(data, null, 2);
          currentThread = data.thread_id || null;
          const box = document.getElementById('approval');
          if (data.status === 'interrupted') {
            document.getElementById('approval-info').textContent = 'Thread: ' + data.thread_id;
            box.style.display = 'block';
          } else {
            box.style.display = 'none';
          }
        }
        async function resume(approved) {
          if (!currentThread) return;
          const r = await fetch('/workflows/' + currentThread + '/resume', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({approved})
          });
          const data = await r.json();
          document.getElementById('result').textContent = JSON.stringify(data, null, 2);
          document.getElementById('approval').style.display = 'none';
          loadUsage();
        }
        loadProviders();
        loadUsage();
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
    try:
        result = await run_task(
            prompt=req.prompt,
            preferred_provider=req.preferred_provider,
            workspace=req.workspace,
            approval_policy=req.approval_policy,
        )
        state = result.get("state") or {}
        if result.get("status") == "completed":
            _record_usage(state, result.get("status"))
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


@app.get("/workflows/{thread_id}/status")
async def workflow_status(thread_id: str):
    if _APP is None:
        raise HTTPException(status_code=503, detail="workflow engine unavailable")
    try:
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = await _APP.aget_state(config)
        values = snapshot.values or {}
        return {
            "thread_id": thread_id,
            "status": "interrupted" if snapshot.next else "completed",
            "next": list(snapshot.next) if snapshot.next else [],
            "task_id": values.get("task_id"),
            "selected_provider": values.get("selected_provider"),
            "approved": values.get("approved"),
            "approval_note": values.get("approval_note"),
            "worktree_path": values.get("worktree_path"),
            "result": values.get("result"),
            "error": values.get("error"),
            "cleaned_up": values.get("cleaned_up"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/workflows/{thread_id}/resume")
async def resume_workflow(thread_id: str, req: ResumeRequest):
    try:
        result = await resume_task(thread_id, req.approved)
        state = result.get("state") or {}
        if result.get("status") == "completed":
            _record_usage(state, result.get("status"))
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


@app.get("/usage")
async def list_usage(limit: int = 50):
    db = SessionLocal()
    try:
        rows = db.query(UsageLedger).order_by(UsageLedger.created_at.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "task_id": r.task_id,
                "provider": r.provider,
                "session_id": r.session_id,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "total_tokens": r.total_tokens,
                "cost_usd": r.cost_usd,
                "source": r.source,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    finally:
        db.close()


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
