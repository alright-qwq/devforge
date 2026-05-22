"""LLM client wrapping the Anthropic Python SDK."""

from __future__ import annotations

from typing import Optional

import anthropic
from anthropic.types import Message

from .config import Config


class LLMClient:
    """Thin wrapper around anthropic.Anthropic with project defaults."""

    def __init__(self, config: Config) -> None:
        if not config.api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not set.\n"
                "  Run: devforge config --set-api-key YOUR_KEY\n"
                "  Or:  export ANTHROPIC_API_KEY=YOUR_KEY"
            )
        self.client = anthropic.Anthropic(api_key=config.api_key)
        self.model = config.model
        self.max_tokens = config.max_tokens

    def create_message(
        self,
        system: str,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        *,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> Message:
        """Send a message to Claude and return the full response."""
        return self.client.messages.create(
            model=model or self.model,
            max_tokens=max_tokens or self.max_tokens,
            system=system,
            tools=tools or [],
            messages=messages,
        )

    def stream_message(
        self,
        system: str,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        *,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ):
        """Stream a response from Claude. Yields event objects."""
        with self.client.messages.stream(
            model=model or self.model,
            max_tokens=max_tokens or self.max_tokens,
            system=system,
            tools=tools or [],
            messages=messages,
        ) as stream:
            yield from stream
