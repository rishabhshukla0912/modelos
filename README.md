# ModelOS — Local Multi-Model AI Orchestration Platform

**Architecture-aligned implementation**  
Coordinates native Codex, Claude Code, and Grok tools through one local interface.

## Current status

- Provider adapters that launch official CLIs (`codex exec`, `claude -p`, `grok -p`)
- Safer sandbox / approval defaults (read-oriented unless policy is auto/full)
- LangGraph workflow that routes and **executes** via real adapters (`engine/workflows`)
- Git worktree helpers (`runtime/git`)
- FastAPI + minimal browser UI + Next.js frontend
- SQLite session/event persistence
- Explicit “unavailable” usage reporting

## Quick start

```bash
git clone https://github.com/rishabhshukla0912/modelos.git
cd modelos
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env

# Backend
uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000

# Frontend (optional)
cd apps/web && npm install && NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev
```

## Key modules

| Path | Purpose |
|------|---------|
| `providers/` | Codex / Claude / Grok adapters |
| `engine/workflows/` | LangGraph supervisor that executes via adapters |
| `runtime/git/` | Worktree isolation helpers |
| `runtime/process/` | Process launch/stream utilities |
| `apps/api/` | FastAPI backend |
| `apps/web/` | Next.js frontend |

## Next

- Integrate worktrees into task start
- Add approval nodes and usage ledger
- Expand Next.js UI (streaming, approvals)
- Replace rule-based router with an LLM if desired

**License:** MIT
