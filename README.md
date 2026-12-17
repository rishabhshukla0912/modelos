# ModelOS — Local Multi-Model AI Orchestration Platform

**Architecture-aligned implementation**  
Coordinates native Codex, Claude Code, and Grok tools through one local interface.

## Current status

Runnable integration-layer core:

- Provider adapter contract
- Real binary detection + version probing
- Session persistence (SQLite)
- Minimal browser UI at `/`
- WebSocket event streaming at `/ws/{session_id}`
- Explicit “unavailable” usage reporting

Full LangGraph workflows, Git worktrees, approval policies, and production UI are still ahead.

## Quick start

```bash
git clone https://github.com/rishabhshukla0912/modelos.git
cd modelos
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env

# Optional: ensure official CLIs are installed and logged in
# codex, claude, grok

uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/` | Minimal UI |
| GET | `/health` | Liveness |
| GET | `/providers` | Tool detection + auth status |
| POST | `/tasks` | Start a session |
| POST | `/tasks/{session_id}/interrupt` | Interrupt |
| WS | `/ws/{session_id}` | Normalized event stream |

## Provider setup

Authenticate each official tool independently. ModelOS never stores or extracts credentials.

## Next milestones

1. Replace stub streams with real Codex App Server / Claude Code / Grok ACP integrations.
2. Add LangGraph supervisor + approval nodes.
3. Git worktree isolation.
4. Full Next.js frontend.
5. Usage ledger dashboard.

See `docs/integration-layer.md` for implementation notes.

**License:** MIT
