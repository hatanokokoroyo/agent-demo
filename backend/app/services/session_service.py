from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Session
from app.models.confirmation_request import ConfirmationRequest
from app.schemas.session import SessionCreateRequest


class SessionNotFoundError(LookupError):
    def __init__(self, session_id: str) -> None:
        super().__init__(session_id)
        self.session_id = session_id


class SessionService:
    def __init__(self, db: AsyncSession, default_working_directory: str) -> None:
        self.db = db
        self.default_working_directory = default_working_directory

    async def create_session(self, payload: SessionCreateRequest) -> Session:
        session_record = Session(
            title=payload.title or "New session",
            model=payload.model,
            status=payload.status,
            working_directory=payload.working_directory or self.default_working_directory,
            environment_json=dict(payload.environment_json),
        )
        self.db.add(session_record)
        await self.db.commit()
        await self.db.refresh(session_record)
        return session_record

    async def list_sessions(self) -> list[Session]:
        statement = select(Session).order_by(Session.updated_at.desc(), Session.created_at.desc())
        result = await self.db.execute(statement)
        return list(result.scalars().all())

    async def get_session(self, session_id: str) -> Session:
        statement = select(Session).where(Session.id == session_id)
        result = await self.db.execute(statement)
        session_record = result.scalar_one_or_none()

        if session_record is None:
            raise SessionNotFoundError(session_id)

        return session_record

    async def get_session_history(self, session_id: str) -> Session:
        statement = (
            select(Session)
            .options(
                selectinload(Session.messages),
                selectinload(Session.confirmation_requests),
                selectinload(Session.command_executions),
                selectinload(Session.trust_rules),
            )
            .where(Session.id == session_id)
        )
        result = await self.db.execute(statement)
        session_record = result.scalar_one_or_none()

        if session_record is None:
            raise SessionNotFoundError(session_id)

        return session_record

    def get_pending_confirmation(self, session_record: Session) -> ConfirmationRequest | None:
        for confirmation in session_record.confirmation_requests:
            if confirmation.status == "pending":
                return confirmation
        return None
