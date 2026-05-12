from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.schemas.history import CommandExecutionRead, ConfirmationRequestRead, MessageRead, SessionHistoryRead
from app.schemas.session import SessionRead
from app.services.approval_service import ApprovalOutcome, ApprovalService
from app.services.command_executor import CommandExecutionError
from app.services.conversation_store import ConversationStore
from app.services.deepseek_service import AssistantResponse, DeepSeekConfigurationError, DeepSeekService
from app.services.session_service import SessionNotFoundError, SessionService
from app.services.tool_registry import ToolExecutionContext, ToolInvocation, ToolRegistry
from app.websocket.manager import WebSocketHub


logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
You are a Linux automation agent.

Rules:
- Use the execute_command tool whenever shell interaction is required.
- Do not claim a command succeeded unless the tool result confirms it.
- If a tool result reports rejection, revision, timeout, failure, or truncation, adapt your next step.
- Keep replies concise and action-oriented.
""".strip()


class AgentOrchestrator:
    def __init__(
        self,
        session_maker: async_sessionmaker[AsyncSession],
        deepseek_service: DeepSeekService,
        tool_registry: ToolRegistry,
        approval_service: ApprovalService,
        websocket_hub: WebSocketHub,
    ) -> None:
        self.session_maker = session_maker
        self.deepseek_service = deepseek_service
        self.tool_registry = tool_registry
        self.approval_service = approval_service
        self.websocket_hub = websocket_hub
        self._session_locks: dict[str, asyncio.Lock] = {}
        self._lock_guard = asyncio.Lock()

    async def handle_user_message(self, session_id: str, content: str, model: str | None) -> None:
        lock = await self._get_session_lock(session_id)
        if lock.locked():
            await self.websocket_hub.broadcast(
                session_id,
                {"type": "error", "message": "This session is already processing another request."},
            )
            return

        async with lock:
            try:
                async with self.session_maker() as db_session:
                    store = ConversationStore(db_session)
                    await store.require_session(session_id)
                    await store.set_session_state(session_id, status="streaming", model=model)
                    await store.append_message(
                        session_id,
                        role="user",
                        kind="user",
                        content=content,
                    )
                    await db_session.commit()

                await self._emit_session_snapshot(session_id)
                await self._run_agent_loop(session_id)
            except SessionNotFoundError:
                await self.websocket_hub.broadcast(session_id, {"type": "error", "message": "Session not found."})
            except DeepSeekConfigurationError as exc:
                await self._set_session_status(session_id, "idle")
                await self.websocket_hub.broadcast(session_id, {"type": "error", "message": str(exc)})
            except Exception as exc:
                logger.exception("Agent loop failed for session %s", session_id)
                await self._set_session_status(session_id, "idle")
                await self.websocket_hub.broadcast(session_id, {"type": "error", "message": str(exc)})

    async def _run_agent_loop(self, session_id: str) -> None:
        while True:
            assistant_response = await self._request_assistant_response(session_id)
            if assistant_response.text:
                await self._persist_and_emit_assistant_text(session_id, assistant_response.text)

            if not assistant_response.tool_calls:
                await self._set_session_status(session_id, "idle")
                await self._emit_session_snapshot(session_id)
                return

            for tool_call in assistant_response.tool_calls:
                await self.websocket_hub.broadcast(
                    session_id,
                    {
                        "type": "tool_call_detected",
                        "tool_call_id": tool_call.id,
                        "tool_name": tool_call.name,
                        "arguments": tool_call.arguments,
                        "command": tool_call.arguments.get("command"),
                    },
                )
                await self._handle_tool_call(session_id, tool_call)

    async def _request_assistant_response(self, session_id: str) -> AssistantResponse:
        async with self.session_maker() as db_session:
            store = ConversationStore(db_session)
            session_record = await store.require_session(session_id)
            messages = await store.build_model_messages(session_id, SYSTEM_PROMPT)

        async def on_delta(delta: str) -> None:
            await self.websocket_hub.broadcast(session_id, {"type": "assistant_delta", "delta": delta})

        return await self.deepseek_service.stream_chat(
            model=session_record.model,
            messages=messages,
            tools=self.tool_registry.as_openai_tools(),
            on_delta=on_delta,
        )

    async def _persist_and_emit_assistant_text(self, session_id: str, content: str) -> None:
        async with self.session_maker() as db_session:
            store = ConversationStore(db_session)
            message = await store.append_message(
                session_id,
                role="assistant",
                kind="assistant",
                content=content,
            )
            await db_session.commit()

        await self.websocket_hub.broadcast(
            session_id,
            {"type": "assistant_message", "message": MessageRead.model_validate(message).model_dump(mode="json")},
        )

    async def _handle_tool_call(self, session_id: str, tool_call: ToolInvocation) -> None:
        async with self.session_maker() as db_session:
            store = ConversationStore(db_session)
            tool_call_message = await store.append_message(
                session_id,
                role="assistant",
                kind="tool_call",
                content="",
                tool_name=tool_call.name,
                tool_call_id=tool_call.id,
                metadata_json={
                    "tool_call": {
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": tool_call.name,
                            "arguments": json.dumps(tool_call.arguments, ensure_ascii=False),
                        },
                    },
                    "arguments": tool_call.arguments,
                },
            )
            await db_session.commit()

        outcome = await self.approval_service.create_request(
            session_id=session_id,
            message_id=tool_call_message.id,
            tool_call_id=tool_call.id,
            tool_name=tool_call.name,
            proposed_command=self._extract_command(tool_call.arguments),
            proposed_args_json=tool_call.arguments,
        )

        await self.websocket_hub.broadcast(
            session_id,
            {
                "type": "assistant_stream_paused",
                "confirmation_id": outcome.confirmation.id,
                "tool_call_id": tool_call.id,
            },
        )

        if outcome.requires_user_input:
            await self.websocket_hub.broadcast(
                session_id,
                {"type": "confirmation_requested", "confirmation": outcome.confirmation.model_dump(mode="json")},
            )
            await self._emit_session_snapshot(session_id)
            outcome = await self.approval_service.wait_for_resolution(outcome.confirmation.id)
        else:
            await self.websocket_hub.broadcast(
                session_id,
                {"type": "confirmation_resolved", "confirmation": outcome.confirmation.model_dump(mode="json")},
            )

        await self._process_confirmation_result(session_id, tool_call, outcome.confirmation)
        await self._emit_session_snapshot(session_id)

    async def _process_confirmation_result(
        self,
        session_id: str,
        tool_call: ToolInvocation,
        confirmation: ConfirmationRequestRead,
    ) -> None:
        decision = confirmation.decision or "blocked"
        if decision == "approve":
            await self._execute_tool(session_id, tool_call, confirmation)
            return

        payload = {
            "status": decision,
            "reason": confirmation.decision_reason,
            "revised_command": confirmation.revised_command,
            "command": confirmation.proposed_command,
        }
        await self._persist_tool_feedback(
            session_id,
            tool_call=tool_call,
            payload=payload,
            execution=None,
        )
        await self._set_session_status(session_id, "streaming")

    async def _execute_tool(
        self,
        session_id: str,
        tool_call: ToolInvocation,
        confirmation: ConfirmationRequestRead,
    ) -> None:
        try:
            execution = await self.tool_registry.execute(
                ToolExecutionContext(session_id=session_id, confirmation_id=confirmation.id),
                tool_call.name,
                tool_call.arguments,
            )
        except CommandExecutionError as exc:
            payload = {
                "status": "blocked",
                "reason": str(exc),
                "command": confirmation.proposed_command,
            }
            await self._persist_tool_feedback(session_id, tool_call=tool_call, payload=payload, execution=None)
            await self._set_session_status(session_id, "streaming")
            return

        payload = self._execution_payload(execution)
        await self._persist_tool_feedback(
            session_id,
            tool_call=tool_call,
            payload=payload,
            execution=execution,
        )
        await self._set_session_status(session_id, "streaming")

    async def _persist_tool_feedback(
        self,
        session_id: str,
        *,
        tool_call: ToolInvocation,
        payload: dict[str, Any],
        execution: CommandExecutionRead | None,
    ) -> None:
        async with self.session_maker() as db_session:
            store = ConversationStore(db_session)
            message = await store.append_message(
                session_id,
                role="tool",
                kind="tool_result",
                content=json.dumps(payload, ensure_ascii=False),
                tool_name=tool_call.name,
                tool_call_id=tool_call.id,
                metadata_json=payload,
            )
            await db_session.commit()

        await self.websocket_hub.broadcast(
            session_id,
            {
                "type": "tool_result",
                "message": MessageRead.model_validate(message).model_dump(mode="json"),
                "execution": execution.model_dump(mode="json") if execution is not None else None,
            },
        )

    def _execution_payload(self, execution: CommandExecutionRead) -> dict[str, Any]:
        return {
            "status": "ok" if execution.exit_code == 0 and not execution.timed_out and not execution.truncated else "error",
            "command": execution.command,
            "stdout": execution.stdout,
            "stderr": execution.stderr,
            "exit_code": execution.exit_code,
            "timed_out": execution.timed_out,
            "truncated": execution.truncated,
            "cwd_before": execution.cwd_before,
            "cwd_after": execution.cwd_after,
            "duration_ms": execution.duration_ms,
        }

    def _extract_command(self, arguments: dict[str, Any]) -> str | None:
        value = arguments.get("command")
        return str(value) if value is not None else None

    async def _emit_session_snapshot(self, session_id: str) -> None:
        async with self.session_maker() as db_session:
            service = SessionService(db_session, default_working_directory=".")
            session_record = await service.get_session(session_id)
            history_record = await service.get_session_history(session_id)
            session_payload = SessionRead.model_validate(session_record)
            pending_confirmation = service.get_pending_confirmation(history_record)

        await self.websocket_hub.broadcast(
            session_id,
            {"type": "session_snapshot", "session": session_payload.model_dump(mode="json")},
        )
        await self.websocket_hub.broadcast(
            session_id,
            {
                "type": "history_snapshot",
                "history": SessionHistoryRead(
                    session=session_payload,
                    messages=[MessageRead.model_validate(item) for item in history_record.messages],
                    confirmation_requests=[
                        ConfirmationRequestRead.model_validate(item)
                        for item in history_record.confirmation_requests
                    ],
                    command_executions=[
                        CommandExecutionRead.model_validate(item)
                        for item in history_record.command_executions
                    ],
                    trust_rules=[],
                    pending_confirmation=(
                        ConfirmationRequestRead.model_validate(pending_confirmation)
                        if pending_confirmation is not None
                        else None
                    ),
                ).model_dump(mode="json"),
            },
        )

    async def _set_session_status(self, session_id: str, status: str) -> None:
        async with self.session_maker() as db_session:
            store = ConversationStore(db_session)
            await store.set_session_state(session_id, status=status)
            await db_session.commit()

    async def _get_session_lock(self, session_id: str) -> asyncio.Lock:
        async with self._lock_guard:
            return self._session_locks.setdefault(session_id, asyncio.Lock())
