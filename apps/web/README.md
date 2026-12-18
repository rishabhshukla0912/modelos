# ModelOS Web (Next.js)

Minimal frontend for the local orchestration API.

## Setup

```bash
cd apps/web
npm install
# or pnpm / yarn
```

## Run

Backend must be running on port 8000:

```bash
# from repo root
uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
```

Then:

```bash
cd apps/web
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev
```

Open http://localhost:3000
