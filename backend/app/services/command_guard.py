from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(slots=True)
class CommandRiskAssessment:
    risk_category: str
    blocked_reason: str | None = None


class CommandGuard:
    _blocked_patterns: tuple[tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"(^|\s)rm\s+-rf\s+/($|\s)"), "Blocked destructive root deletion."),
        (re.compile(r"\b(shutdown|reboot|poweroff|halt)\b"), "Blocked system power command."),
        (re.compile(r"\bmkfs(\.[a-z0-9]+)?\b", re.IGNORECASE), "Blocked filesystem formatting command."),
        (re.compile(r"\bdd\s+if=.*\s+of=/dev/", re.IGNORECASE), "Blocked raw device write command."),
        (re.compile(r":\(\)\s*\{\s*:\|:\&\s*\};:"), "Blocked fork bomb pattern."),
        (re.compile(r"\b(exit|logout)\b"), "Blocked shell termination command."),
    )

    _category_patterns: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("read", re.compile(r"^\s*(pwd|ls|cat|head|tail|grep|find|stat|du|df|ps|whoami|id|env)\b")),
        ("network", re.compile(r"^\s*(curl|wget|ssh|scp|rsync|git\s+clone)\b")),
        ("package", re.compile(r"^\s*(apt|apt-get|yum|dnf|pip|python3\s+-m\s+pip|npm|pnpm|yarn)\b")),
        ("write", re.compile(r"^\s*(mkdir|touch|cp|mv|rm|tee|sed|awk|tar|unzip|zip|chmod|chown)\b")),
        ("system", re.compile(r"^\s*(sudo|systemctl|service|kill|pkill|mount|umount)\b")),
    )

    def assess(self, command: str) -> CommandRiskAssessment:
        normalized = command.strip()
        if not normalized:
            return CommandRiskAssessment(risk_category="unknown", blocked_reason="Command cannot be empty.")

        for pattern, reason in self._blocked_patterns:
            if pattern.search(normalized):
                return CommandRiskAssessment(risk_category=self._categorize(normalized), blocked_reason=reason)

        return CommandRiskAssessment(risk_category=self._categorize(normalized))

    def _categorize(self, command: str) -> str:
        for category, pattern in self._category_patterns:
            if pattern.search(command):
                return category
        return "unknown"
