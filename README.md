# Agent Demo

This repository implements a full-stack AI agent framework described in [docs/implementation-plan.md](docs/implementation-plan.md) and [.github/requirement.md](.github/requirement.md).

## What is implemented

### Backend

The FastAPI backend in `backend/` provides:

- async SQLite persistence with SQLAlchemy for sessions, messages, confirmation requests, command executions, and trust rules
- REST endpoints for health, session creation, session listing, session detail, and session history
- WebSocket session channels for live chat, streaming deltas, confirmation prompts, and tool results
- DeepSeek tool-calling integration wrapper
- mandatory approval flow for command execution, including reject, revise, and trust-rule paths
- Linux command execution with persistent working directory and environment capture per session

### Frontend

The Vue app in `frontend/` provides:

- session list and chat workspace
- live assistant streaming UI
- persistent confirmation drawer for approve, reject, revise, and trust-rule actions
- session recovery by reloading history and pending confirmation state

## Local development

### Backend

The current WSL environment already validated with Python 3.10.

```bash
cd backend
python3 -m pip install --user -e '.[dev]'
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend expects the API at `http://localhost:8000` by default.

## Configuration

Copy and adjust the example files if needed:

- `backend/.env.example`
- `frontend/.env.example`

Important backend variables:

- `DEEPSEEK_API_KEY`
- `DEEPSEEK_BASE_URL`
- `DATABASE_URL`
- `COMMAND_TIMEOUT_SECONDS`
- `COMMAND_OUTPUT_LIMIT`
- `WORKSPACE_ROOT`

## Validation

Verified commands:

```bash
cd backend && pytest
cd frontend && npm run build
```

## Implemented HTTP and WebSocket surfaces

REST endpoints:

- `GET /api/health`
- `POST /api/sessions`
- `GET /api/sessions`
- `GET /api/sessions/{session_id}`
- `GET /api/sessions/{session_id}/history`

WebSocket endpoint:

- `GET /ws/sessions/{session_id}`
