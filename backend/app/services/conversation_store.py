from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.message import Message
from app.models.session import Session
from app.services.session_service import SessionNotFoundError


class ConversationStore:
    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def require_session(self, session_id: str) -> Session:
        statement = select(Session).where(Session.id == session_id)
        result = await self.db_session.execute(statement)
        session_record = result.scalar_one_or_none()
        if session_record is None:
            raise SessionNotFoundError(session_id)
        return session_record

    async def set_session_state(
        self,
        session_id: str,
        *,
        status: str | None = None,
        model: str | None = None,
    ) -> Session:
        session_record = await self.require_session(session_id)
        if status is not None:
            session_record.status = status
        if model is not None:
            session_record.model = model
        await self.db_session.flush()
        return session_record

    async def append_message(
        self,
        session_id: str,
        *,
        role: str,
        kind: str,
        content: str | None = None,
        tool_name: str | None = None,
        tool_call_id: str | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> Message:
        sequence = await self._next_sequence(session_id)
        message = Message(
            session_id=session_id,
            sequence=sequence,
            role=role,
            kind=kind,
            content=content or "",
            tool_name=tool_name,
            tool_call_id=tool_call_id,
            metadata_json=metadata_json or {},
        )
        self.db_session.add(message)
        await self.db_session.flush()
        await self.db_session.refresh(message)
        return message

    async def list_messages(self, session_id: str) -> list[Message]:
        statement = select(Message).where(Message.session_id == session_id).order_by(Message.sequence.asc())
        result = await self.db_session.execute(statement)
        return list(result.scalars().all())

    async def build_model_messages(self, session_id: str, system_prompt: str) -> list[dict[str, Any]]:
        payload: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        messages = await self.list_messages(session_id)

        for message in messages:
            if message.kind == "tool_call":
                tool_call = message.metadata_json.get("tool_call")
                if not tool_call:
                    tool_call = {
                        "id": message.tool_call_id,
                        "type": "function",
                        "function": {
                            "name": message.tool_name,
                            "arguments": json.dumps(message.metadata_json.get("arguments", {}), ensure_ascii=False),
                        },
                    }
                payload.append(
                    {
                        "role": "assistant",
                        "content": message.content or "",
                        "tool_calls": [tool_call],
                    }
                )
                continue

            if message.role == "tool":
                payload.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.tool_call_id,
                        "content": message.content or "",
                    }
                )
                continue

            payload.append({"role": message.role, "content": message.content or ""})

        return payload

    async def _next_sequence(self, session_id: str) -> int:
        statement = select(func.max(Message.sequence)).where(Message.session_id == session_id)
        result = await self.db_session.execute(statement)
        current = result.scalar_one()
        return (current or 0) + 1
