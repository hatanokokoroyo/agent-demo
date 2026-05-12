# Agent Demo Implementation Plan

## 1. Scope

This repository will implement a full-stack AI agent framework that satisfies the requirements in `.github/requirement.md`.

Primary goals:

- FastAPI backend on Python 3.
- Vue frontend with a chat workspace and persistent confirmation modal.
- DeepSeek V4 Flash/Pro integration through native tool calling.
- Linux command execution with mandatory approval, optional session trust rules, and durable history.
- SQLite persistence for sessions, messages, confirmation requests, trust rules, and command results.

## 2. Fixed Architecture

### 2.1 Repository Layout

```
backend/
  app/
    api/
    core/
    db/
    models/
    schemas/
    services/
    websocket/
    main.py
  tests/
frontend/
  src/
    api/
    components/
    stores/
    views/
    router/
shared/
docs/
```

### 2.2 Main Runtime Components

- `ToolRegistry`: registers tools with name, description, JSON schema, and execution handler.
- `DeepSeekService`: wraps model calls, streaming, and tool call parsing.
- `AgentOrchestrator`: owns the turn loop: user input -> model stream -> tool call interception -> confirmation -> execution -> model continuation.
- `ApprovalService`: creates confirmation records, resolves user decisions, applies trust rules, and resumes pending workflows.
- `CommandExecutor`: runs Linux shell commands with configurable timeout and output truncation while preserving session cwd and env.
- `SessionService`: creates sessions, restores history, and exposes REST views.
- `WebSocketHub`: pushes streaming deltas, confirmation requests, and resume events to the connected client.

### 2.3 Persistence Model

Tables:

- `sessions`
  - `id`, `title`, `model`, `status`, `working_directory`, `environment_json`, `created_at`, `updated_at`
- `messages`
  - `id`, `session_id`, `sequence`, `role`, `kind`, `content`, `tool_name`, `tool_call_id`, `metadata_json`, `created_at`
- `confirmation_requests`
  - `id`, `session_id`, `message_id`, `tool_name`, `proposed_command`, `proposed_args_json`, `risk_category`, `status`, `decision`, `decision_reason`, `revised_command`, `approval_basis`, `created_at`, `resolved_at`
- `command_executions`
  - `id`, `confirmation_request_id`, `session_id`, `command`, `cwd_before`, `cwd_after`, `stdout`, `stderr`, `exit_code`, `timed_out`, `truncated`, `duration_ms`, `created_at`
- `trust_rules`
  - `id`, `session_id`, `scope`, `risk_category`, `tool_name`, `created_at`

Status rules:

- Only one confirmation request can be `pending` for a given tool call id.
- Reconnect must reuse the same pending confirmation record.
- Auto-approved requests still create a confirmation record with `approval_basis`.

### 2.4 WebSocket Contract

Client -> server messages:

- `user_message`
  - `{ "type": "user_message", "content": string, "model": "deepseek-chat" | "deepseek-reasoner" }`
- `confirmation_decision`
  - `{ "type": "confirmation_decision", "confirmationId": string, "decision": "approve" | "reject" | "revise", "reason"?: string, "revisedCommand"?: string, "trustScope"?: "none" | "session" | "category" }`
- `ping`

Server -> client messages:

- `session_snapshot`
- `history_snapshot`
- `assistant_delta`
- `assistant_message`
- `assistant_stream_paused`
- `tool_call_detected`
- `confirmation_requested`
- `confirmation_resolved`
- `tool_result`
- `error`

Contract rules:

- The server streams `assistant_delta` until a tool call is detected.
- Once a tool call appears, the server emits `assistant_stream_paused`, persists state, and waits indefinitely for the confirmation decision.
- On reconnect, the server replays snapshots and any `pending` confirmation.

### 2.5 Command Execution Contract

- Commands run with `/bin/bash --noprofile --norc -lc`.
- Session cwd and env are restored from the database before each command.
- After each command, the executor captures updated cwd and env using a unique sentinel block appended to stdout.
- Output size and timeout are configurable.
- The executor blocks obviously destructive patterns before execution and tags every request with a risk category.

## 3. Implementation Decisions

### 3.1 Backend Stack

- FastAPI
- SQLAlchemy 2.x with async SQLite driver `aiosqlite`
- Pydantic v2
- `openai` Python SDK for DeepSeek-compatible API usage
- `anyio` / `asyncio` for streaming and pending confirmation waits

### 3.2 Frontend Stack

- Vue 3 + TypeScript + Vite
- Pinia for state
- Vue Router
- Native WebSocket client

### 3.3 Config Surface

Environment variables:

- `DEEPSEEK_API_KEY`
- `DEEPSEEK_BASE_URL` default `https://api.deepseek.com`
- `DATABASE_URL` default SQLite in `backend/data/agent_demo.db`
- `COMMAND_TIMEOUT_SECONDS`
- `COMMAND_OUTPUT_LIMIT`
- `WORKSPACE_ROOT`
- `CORS_ORIGINS`

## 4. Delivery Phases

### Phase 1: Foundation

- Project skeleton, dependencies, configuration, database session setup.
- ORM models and Pydantic schemas.
- REST endpoints for sessions and history.

### Phase 2: Agent Backend

- Tool registry.
- DeepSeek streaming wrapper.
- Approval service.
- Command executor.
- Agent orchestrator and WebSocket endpoint.

### Phase 3: Frontend

- Session list and chat view.
- Streaming message rendering.
- Persistent confirmation modal with approve, reject, revise, and trust options.
- Reconnect and resume pending confirmation.

### Phase 4: Validation

- Backend unit tests for command execution and approval rules.
- Frontend type check.
- Basic integration smoke path.

## 5. Subagent Execution Plan

The main agent keeps architectural control and delegates code generation in this exact order.

### Subagent A: Backend skeleton and persistence

Context to pass:

- This plan document.
- `.github/requirement.md`.
- Fixed repository layout.
- Required ORM tables and REST endpoints.

Allowed edits:

- `backend/pyproject.toml`
- `backend/app/**`
- `backend/tests/**`
- root `.gitignore`
- root `README.md` if needed for setup

Must not do:

- No frontend files.
- No changes to the WebSocket event names defined above.

Expected output:

- Runnable FastAPI app with DB models, settings, and session/history REST API.

### Subagent B: Agent runtime and command approval flow

Context to pass:

- All files from Subagent A.
- This plan document.
- Fixed WebSocket and command execution contracts.

Allowed edits:

- `backend/app/services/**`
- `backend/app/websocket/**`
- `backend/app/api/**`
- targeted updates to models or schemas only if contract requires it

Must not do:

- No frontend files.
- Preserve REST response shapes from Subagent A unless absolutely required, then update schemas consistently.

Expected output:

- Streaming orchestration, pending confirmation persistence, trust rules, command execution, and DeepSeek integration stubs wired end to end.

### Subagent C: Frontend application

Context to pass:

- This plan document.
- Requirement document.
- Actual backend REST and WebSocket payload schemas after Subagent B.

Allowed edits:

- `frontend/**`
- optional root setup docs

Must not do:

- No backend API shape changes.

Expected output:

- Vite Vue app with session list, chat transcript, streaming UI, and confirmation modal that can resume pending requests.

### Subagent D: Tests and polish

Context to pass:

- Full codebase after A, B, C.
- Any failing checks.

Allowed edits:

- Focused fixes across touched files.
- Tests and docs.

Must not do:

- No new architectural abstractions unless required to resolve a failing validation.

Expected output:

- Green targeted checks or a precise list of residual failures.

## 6. Validation Checklist

- Backend imports cleanly.
- SQLite migrations or auto-create path works on first run.
- Session creation and history REST endpoints work.
- WebSocket can connect and replay pending confirmation state.
- Approve, reject, and revise flows all persist records.
- Auto-approval writes an explicit `approval_basis`.
- Command timeout and output truncation are exercised by tests.
- Frontend passes `npm run build` or `npm run type-check`.
