from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.session import SessionRead


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    sequence: int
    role: str
    kind: str
    content: str | None = None
    tool_name: str | None = None
    tool_call_id: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConfirmationRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    message_id: str | None = None
    tool_call_id: str | None = None
    tool_name: str
    proposed_command: str | None = None
    proposed_args_json: dict[str, Any] = Field(default_factory=dict)
    risk_category: str
    status: str
    decision: str | None = None
    decision_reason: str | None = None
    revised_command: str | None = None
    approval_basis: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class CommandExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    confirmation_request_id: str | None = None
    session_id: str
    command: str
    cwd_before: str
    cwd_after: str
    stdout: str
    stderr: str
    exit_code: int | None = None
    timed_out: bool
    truncated: bool
    duration_ms: int
    created_at: datetime


class TrustRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    scope: str
    risk_category: str | None = None
    tool_name: str | None = None
    created_at: datetime


class SessionHistoryRead(BaseModel):
    session: SessionRead
    messages: list[MessageRead] = Field(default_factory=list)
    confirmation_requests: list[ConfirmationRequestRead] = Field(default_factory=list)
    command_executions: list[CommandExecutionRead] = Field(default_factory=list)
    trust_rules: list[TrustRuleRead] = Field(default_factory=list)
    pending_confirmation: ConfirmationRequestRead | None = None
