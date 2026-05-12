from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from app.services.command_executor import CommandExecutor


ToolHandler = Callable[["ToolExecutionContext", dict[str, Any]], Awaitable[Any]]


@dataclass(slots=True)
class ToolExecutionContext:
    session_id: str
    confirmation_id: str | None = None


@dataclass(slots=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: ToolHandler
    requires_confirmation: bool = True


@dataclass(slots=True)
class ToolInvocation:
    id: str
    name: str
    arguments: dict[str, Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        self._definitions[definition.name] = definition

    def get(self, name: str) -> ToolDefinition | None:
        return self._definitions.get(name)

    def as_openai_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": definition.name,
                    "description": definition.description,
                    "parameters": definition.parameters,
                },
            }
            for definition in self._definitions.values()
        ]

    async def execute(
        self,
        context: ToolExecutionContext,
        name: str,
        arguments: dict[str, Any],
    ) -> Any:
        definition = self.get(name)
        if definition is None:
            raise ValueError(f"Unknown tool: {name}")
        return await definition.handler(context, arguments)


def build_default_tool_registry(command_executor: CommandExecutor) -> ToolRegistry:
    registry = ToolRegistry()

    async def execute_command(context: ToolExecutionContext, arguments: dict[str, Any]) -> Any:
        command = str(arguments.get("command", ""))
        return await command_executor.execute(context.session_id, command, context.confirmation_id)

    registry.register(
        ToolDefinition(
            name="execute_command",
            description=(
                "Execute a Linux shell command in the current session workspace. "
                "Use this tool whenever you need to inspect files, run shell commands, or change shell state."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The exact Linux shell command to execute.",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Short explanation for why this command is needed.",
                    },
                },
                "required": ["command"],
                "additionalProperties": False,
            },
            handler=execute_command,
            requires_confirmation=True,
        )
    )
    return registry
