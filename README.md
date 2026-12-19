# ModelOS

Local orchestration for the native Codex, Claude Code, and Grok CLIs.

The console talks to a localhost API. The API launches the official CLIs, keeps projects and turns in SQLite, and never stores credentials.

## What is implemented

- Provider adapters (`codex exec`, `claude -p`, `grok -p`) with a native login probe that returns a boolean, not credentials
- Capability-aware routing, with an operator override
- LangGraph workflow: route, worktree, approval interrupt, execute, cleanup, SQLite checkpointer
- Sequential multi-agent run with one retry per step
- Projects, shared history, and handoff that carries prior turns
- Registered git repos, worktree file list, side-by-side diff, rollback
- Usage ledger that stays null when the CLI does not emit tokens
- Recover endpoint that re-runs on the existing worktree after a drop
- Operator console that uses the API when it is up, and a local simulation when it is not

Not in this build: Codex App Server and Grok ACP transports. The adapter contract is stable so those can replace the CLI launch later.

## Install

```bash
git clone https://github.com/rishabhshukla0912/modelos.git
cd modelos
bash scripts/install.sh
```

## Run

```bash
source .venv/bin/activate
uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd apps/web
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev
```

Authenticate each CLI yourself (`codex login`, `claude`, `grok`). ModelOS only probes status.

## Tests

```bash
pytest
```
