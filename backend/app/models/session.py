from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(255), default="New session")
    model: Mapped[str] = mapped_column(String(100), default="deepseek-chat")
    status: Mapped[str] = mapped_column(String(50), default="idle")
    working_directory: Mapped[str] = mapped_column(String(1024), default=".")
    environment_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="Message.sequence",
    )
    confirmation_requests: Mapped[list["ConfirmationRequest"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ConfirmationRequest.created_at",
    )
    command_executions: Mapped[list["CommandExecution"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="CommandExecution.created_at",
    )
    trust_rules: Mapped[list["TrustRule"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="TrustRule.created_at",
    )
