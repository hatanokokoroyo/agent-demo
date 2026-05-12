from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from openai import AsyncOpenAI

from app.core.settings import Settings
from app.services.tool_registry import ToolInvocation


DeltaCallback = Callable[[str], Awaitable[None]]


class DeepSeekConfigurationError(Exception):
    pass


@dataclass(slots=True)
class _ToolCallAccumulator:
    index: int
    id: str = ""
    name: str = ""
    argument_chunks: list[str] = field(default_factory=list)

    def to_invocation(self) -> ToolInvocation:
        argument_text = "".join(self.argument_chunks) or "{}"
        arguments = json.loads(argument_text)
        return ToolInvocation(id=self.id, name=self.name, arguments=arguments)


@dataclass(slots=True)
class AssistantResponse:
    text: str
    tool_calls: list[ToolInvocation]


class DeepSeekService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: AsyncOpenAI | None = None

    async def stream_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_delta: DeltaCallback | None = None,
    ) -> AssistantResponse:
        client = self._get_client()
        stream = await client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            parallel_tool_calls=False,
            stream=True,
        )

        text_parts: list[str] = []
        tool_call_state: dict[int, _ToolCallAccumulator] = {}

        async for chunk in stream:
            if not chunk.choices:
                continue

            choice = chunk.choices[0]
            delta = choice.delta

            if delta.content:
                text_parts.append(delta.content)
                if on_delta is not None:
                    await on_delta(delta.content)

            if delta.tool_calls:
                for tool_call in delta.tool_calls:
                    index = tool_call.index or 0
                    current = tool_call_state.setdefault(index, _ToolCallAccumulator(index=index))
                    if tool_call.id:
                        current.id = tool_call.id
                    if tool_call.function and tool_call.function.name:
                        current.name = tool_call.function.name
                    if tool_call.function and tool_call.function.arguments:
                        current.argument_chunks.append(tool_call.function.arguments)

        return AssistantResponse(
            text="".join(text_parts),
            tool_calls=[tool_call_state[index].to_invocation() for index in sorted(tool_call_state)],
        )

    def _get_client(self) -> AsyncOpenAI:
        if not self.settings.deepseek_api_key:
            raise DeepSeekConfigurationError("DEEPSEEK_API_KEY is not configured.")
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key=self.settings.deepseek_api_key,
                base_url=self.settings.deepseek_base_url,
            )
        return self._client
