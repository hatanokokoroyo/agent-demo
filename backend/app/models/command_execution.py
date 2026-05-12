from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class CommandExecution(Base):
    __tablename__ = "command_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    confirmation_request_id: Mapped[str | None] = mapped_column(
        ForeignKey("confirmation_requests.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    command: Mapped[str] = mapped_column(Text)
    cwd_before: Mapped[str] = mapped_column(String(1024))
    cwd_after: Mapped[str] = mapped_column(String(1024))
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    confirmation_request: Mapped["ConfirmationRequest | None"] = relationship(
        back_populates="command_executions"
    )
    session: Mapped["Session"] = relationship(back_populates="command_executions")
