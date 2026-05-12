from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.schemas.history import CommandExecutionRead, ConfirmationRequestRead, MessageRead, SessionHistoryRead, TrustRuleRead
from app.schemas.session import SessionRead
from app.services.agent_orchestrator import AgentOrchestrator
from app.services.approval_service import ApprovalService
from app.services.session_service import SessionNotFoundError, SessionService
from app.websocket.manager import WebSocketHub


logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws/sessions/{session_id}")
async def session_socket(websocket: WebSocket, session_id: str) -> None:
    hub: WebSocketHub = websocket.app.state.websocket_hub
    orchestrator: AgentOrchestrator = websocket.app.state.agent_orchestrator
    approval_service: ApprovalService = websocket.app.state.approval_service
    session_maker = websocket.app.state.session_maker
    settings = websocket.app.state.settings

    await hub.connect(session_id, websocket)
    background_tasks: set[asyncio.Task[None]] = set()

    try:
        async with session_maker() as db_session:
            service = SessionService(db_session, default_working_directory=str(settings.workspace_root))
            session_record = await service.get_session(session_id)
            history_record = await service.get_session_history(session_id)
            pending_confirmation = service.get_pending_confirmation(history_record)
            history = SessionHistoryRead(
                session=SessionRead.model_validate(session_record),
                messages=[MessageRead.model_validate(item) for item in history_record.messages],
                confirmation_requests=[
                    ConfirmationRequestRead.model_validate(item)
                    for item in history_record.confirmation_requests
                ],
                command_executions=[
                    CommandExecutionRead.model_validate(item)
                    for item in history_record.command_executions
                ],
                trust_rules=[TrustRuleRead.model_validate(item) for item in history_record.trust_rules],
                pending_confirmation=(
                    ConfirmationRequestRead.model_validate(pending_confirmation)
                    if pending_confirmation is not None
                    else None
                ),
            )

        await hub.send_to_socket(
            websocket,
            {"type": "session_snapshot", "session": history.session.model_dump(mode="json")},
        )
        await hub.send_to_socket(
            websocket,
            {"type": "history_snapshot", "history": history.model_dump(mode="json")},
        )
        if history.pending_confirmation is not None:
            await hub.send_to_socket(
                websocket,
                {
                    "type": "confirmation_requested",
                    "confirmation": history.pending_confirmation.model_dump(mode="json"),
                },
            )

        while True:
            payload = await websocket.receive_json()
            message_type = payload.get("type")

            if message_type == "ping":
                await hub.send_to_socket(websocket, {"type": "pong"})
                continue

            if message_type == "user_message":
                content = str(payload.get("content", "")).strip()
                model = payload.get("model")
                if not content:
                    await hub.send_to_socket(websocket, {"type": "error", "message": "Message content cannot be empty."})
                    continue

                task = asyncio.create_task(orchestrator.handle_user_message(session_id, content, model))
                background_tasks.add(task)
                task.add_done_callback(background_tasks.discard)
                continue

            if message_type == "confirmation_decision":
                confirmation_id = payload.get("confirmationId")
                decision = payload.get("decision")
                if decision not in {"approve", "reject", "revise"}:
                    await hub.send_to_socket(websocket, {"type": "error", "message": "Invalid confirmation decision."})
                    continue

                confirmation = await approval_service.resolve_request(
                    str(confirmation_id),
                    decision=decision,
                    reason=payload.get("reason"),
                    revised_command=payload.get("revisedCommand"),
                    trust_scope=payload.get("trustScope", "none"),
                )
                await hub.broadcast(
                    session_id,
                    {"type": "confirmation_resolved", "confirmation": confirmation.model_dump(mode="json")},
                )
                continue

            await hub.send_to_socket(websocket, {"type": "error", "message": f"Unsupported message type: {message_type}"})
    except SessionNotFoundError:
        await websocket.close(code=4404)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket session failed for %s", session_id)
    finally:
        await hub.disconnect(session_id, websocket)