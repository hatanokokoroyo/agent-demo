from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db_session
from app.schemas.history import (
    CommandExecutionRead,
    ConfirmationRequestRead,
    MessageRead,
    SessionHistoryRead,
    TrustRuleRead,
)
from app.schemas.session import SessionCreateRequest, SessionListResponse, SessionRead
from app.services.session_service import SessionNotFoundError, SessionService


router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_session_service(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> SessionService:
    settings = request.app.state.settings
    return SessionService(db=db, default_working_directory=str(settings.workspace_root))


def _not_found_error(session_id: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Session '{session_id}' was not found",
    )


@router.post("", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionCreateRequest,
    service: SessionService = Depends(get_session_service),
) -> SessionRead:
    session_record = await service.create_session(payload)
    return SessionRead.model_validate(session_record)


@router.get("", response_model=SessionListResponse)
async def list_sessions(
    service: SessionService = Depends(get_session_service),
) -> SessionListResponse:
    sessions = await service.list_sessions()
    return SessionListResponse(items=[SessionRead.model_validate(item) for item in sessions])


@router.get("/{session_id}", response_model=SessionRead)
async def get_session_detail(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> SessionRead:
    try:
        session_record = await service.get_session(session_id)
    except SessionNotFoundError as exc:
        raise _not_found_error(session_id) from exc

    return SessionRead.model_validate(session_record)


@router.get("/{session_id}/history", response_model=SessionHistoryRead)
async def get_session_history(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> SessionHistoryRead:
    try:
        session_record = await service.get_session_history(session_id)
    except SessionNotFoundError as exc:
        raise _not_found_error(session_id) from exc

    pending_confirmation = service.get_pending_confirmation(session_record)
    return SessionHistoryRead(
        session=SessionRead.model_validate(session_record),
        messages=[MessageRead.model_validate(item) for item in session_record.messages],
        confirmation_requests=[
            ConfirmationRequestRead.model_validate(item)
            for item in session_record.confirmation_requests
        ],
        command_executions=[
            CommandExecutionRead.model_validate(item)
            for item in session_record.command_executions
        ],
        trust_rules=[TrustRuleRead.model_validate(item) for item in session_record.trust_rules],
        pending_confirmation=(
            ConfirmationRequestRead.model_validate(pending_confirmation)
            if pending_confirmation is not None
            else None
        ),
    )
