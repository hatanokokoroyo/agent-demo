from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import ConfirmationRequest, Session, TrustRule
from app.schemas.history import ConfirmationRequestRead
from app.services.command_guard import CommandGuard
from app.services.session_service import SessionNotFoundError


@dataclass(slots=True)
class ApprovalOutcome:
    confirmation: ConfirmationRequestRead
    requires_user_input: bool
    auto_approved: bool = False


class ApprovalService:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession]) -> None:
        self.session_maker = session_maker
        self.guard = CommandGuard()
        self._waiters: dict[str, asyncio.Event] = {}
        self._waiters_lock = asyncio.Lock()

    async def create_request(
        self,
        *,
        session_id: str,
        message_id: str,
        tool_call_id: str,
        tool_name: str,
        proposed_command: str | None,
        proposed_args_json: dict[str, object],
    ) -> ApprovalOutcome:
        assessment = self.guard.assess(proposed_command or "")

        async with self.session_maker() as db_session:
            session_record = await self._require_session(db_session, session_id)
            matching_rule = None
            if assessment.blocked_reason is None:
                matching_rule = await self._find_matching_rule(
                    db_session,
                    session_id=session_id,
                    tool_name=tool_name,
                    risk_category=assessment.risk_category,
                )

            confirmation = ConfirmationRequest(
                session_id=session_id,
                message_id=message_id,
                tool_call_id=tool_call_id,
                tool_name=tool_name,
                proposed_command=proposed_command,
                proposed_args_json=proposed_args_json,
                risk_category=assessment.risk_category,
                status="pending",
            )

            if assessment.blocked_reason is not None:
                confirmation.status = "resolved"
                confirmation.decision = "blocked"
                confirmation.decision_reason = assessment.blocked_reason
                confirmation.approval_basis = "blocked_by_policy"
                confirmation.resolved_at = self._utc_now()
                session_record.status = "idle"
            elif matching_rule is not None:
                confirmation.status = "resolved"
                confirmation.decision = "approve"
                confirmation.approval_basis = self._approval_basis_for_rule(matching_rule)
                confirmation.resolved_at = self._utc_now()
                session_record.status = "executing"
            else:
                session_record.status = "waiting_confirmation"

            db_session.add(confirmation)
            await db_session.commit()
            await db_session.refresh(confirmation)

            return ApprovalOutcome(
                confirmation=ConfirmationRequestRead.model_validate(confirmation),
                requires_user_input=confirmation.status == "pending",
                auto_approved=matching_rule is not None,
            )

    async def wait_for_resolution(self, confirmation_id: str) -> ApprovalOutcome:
        while True:
            async with self.session_maker() as db_session:
                confirmation = await self._require_confirmation(db_session, confirmation_id)
                if confirmation.status != "pending":
                    return ApprovalOutcome(
                        confirmation=ConfirmationRequestRead.model_validate(confirmation),
                        requires_user_input=False,
                        auto_approved=confirmation.approval_basis is not None
                        and confirmation.approval_basis != "manual",
                    )

            event = await self._get_waiter(confirmation_id)
            await event.wait()

    async def resolve_request(
        self,
        confirmation_id: str,
        *,
        decision: Literal["approve", "reject", "revise"],
        reason: str | None = None,
        revised_command: str | None = None,
        trust_scope: Literal["none", "session", "category"] = "none",
    ) -> ConfirmationRequestRead:
        async with self.session_maker() as db_session:
            confirmation = await self._require_confirmation(db_session, confirmation_id)
            if confirmation.status != "pending":
                return ConfirmationRequestRead.model_validate(confirmation)

            session_record = await self._require_session(db_session, confirmation.session_id)
            confirmation.status = "resolved"
            confirmation.decision = decision
            confirmation.decision_reason = reason
            confirmation.revised_command = revised_command
            confirmation.resolved_at = self._utc_now()
            confirmation.approval_basis = "manual"

            if decision == "approve":
                session_record.status = "executing"
                if trust_scope == "session":
                    db_session.add(TrustRule(session_id=session_record.id, scope="session", tool_name=confirmation.tool_name))
                    confirmation.approval_basis = "manual + session trust rule"
                elif trust_scope == "category":
                    db_session.add(
                        TrustRule(
                            session_id=session_record.id,
                            scope="category",
                            risk_category=confirmation.risk_category,
                            tool_name=confirmation.tool_name,
                        )
                    )
                    confirmation.approval_basis = "manual + category trust rule"
            else:
                session_record.status = "streaming"

            await db_session.commit()
            await db_session.refresh(confirmation)

        await self._signal_waiter(confirmation_id)
        return ConfirmationRequestRead.model_validate(confirmation)

    async def _require_session(self, db_session: AsyncSession, session_id: str) -> Session:
        statement = select(Session).where(Session.id == session_id)
        result = await db_session.execute(statement)
        session_record = result.scalar_one_or_none()
        if session_record is None:
            raise SessionNotFoundError(session_id)
        return session_record

    async def _require_confirmation(
        self,
        db_session: AsyncSession,
        confirmation_id: str,
    ) -> ConfirmationRequest:
        statement = select(ConfirmationRequest).where(ConfirmationRequest.id == confirmation_id)
        result = await db_session.execute(statement)
        confirmation = result.scalar_one_or_none()
        if confirmation is None:
            raise ValueError(f"Unknown confirmation: {confirmation_id}")
        return confirmation

    async def _find_matching_rule(
        self,
        db_session: AsyncSession,
        *,
        session_id: str,
        tool_name: str,
        risk_category: str,
    ) -> TrustRule | None:
        session_rule_stmt = select(TrustRule).where(
            TrustRule.session_id == session_id,
            TrustRule.scope == "session",
        )
        session_rule_result = await db_session.execute(session_rule_stmt)
        session_rule = session_rule_result.scalar_one_or_none()
        if session_rule is not None:
            return session_rule

        category_rule_stmt = select(TrustRule).where(
            TrustRule.session_id == session_id,
            TrustRule.scope == "category",
            TrustRule.tool_name == tool_name,
            TrustRule.risk_category == risk_category,
        )
        category_rule_result = await db_session.execute(category_rule_stmt)
        return category_rule_result.scalar_one_or_none()

    def _approval_basis_for_rule(self, rule: TrustRule) -> str:
        if rule.scope == "session":
            return f"auto-approved by session trust rule {rule.id}"
        return f"auto-approved by category trust rule {rule.id}"

    def _utc_now(self) -> datetime:
        return datetime.now(timezone.utc)

    async def _get_waiter(self, confirmation_id: str) -> asyncio.Event:
        async with self._waiters_lock:
            return self._waiters.setdefault(confirmation_id, asyncio.Event())

    async def _signal_waiter(self, confirmation_id: str) -> None:
        async with self._waiters_lock:
            event = self._waiters.setdefault(confirmation_id, asyncio.Event())
            event.set()
            self._waiters.pop(confirmation_id, None)
