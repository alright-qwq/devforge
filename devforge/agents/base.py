"""Base agent — shared agent loop, tool execution, and result formatting."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

from anthropic.types import Message

from ..llm import LLMClient
from ..tools import AgentTools
from ..memory import Memory


@dataclass
class AgentResult:
    """Structured result from an agent run."""
    agent: str
    content: str
    tool_calls_made: int = 0
    tokens_used: int = 0
    success: bool = True
    error: str = ""


class BaseAgent:
    """Specialized AI agent with tool access and persistent memory.

    Subclasses override ``name``, ``description``, and ``system_prompt``.
    """

    name: str = "base"
    description: str = "Generic agent"
    system_prompt: str = "You are a helpful software development assistant."
    max_turns: int = 12

    def __init__(self, llm: LLMClient, tools: AgentTools, memory: Memory) -> None:
        self.llm = llm
        self.tools = tools
        self.memory = memory
        self._last_result: Optional[AgentResult] = None

    # ── subclass extension points ──────────────────────────────────

    def build_system_prompt(self) -> str:
        """Override to inject dynamic context into the system prompt."""
        return self.system_prompt

    # ── main loop ──────────────────────────────────────────────────

    def run(self, user_message: str) -> AgentResult:
        """Execute the agent loop: think → act → observe → respond."""
        system = self.build_system_prompt()
        tool_defs = self.tools.get_tool_definitions()

        messages: list[dict] = [{"role": "user", "content": user_message}]
        total_tool_calls = 0

        for _turn in range(self.max_turns):
            try:
                response: Message = self.llm.create_message(
                    system=system, messages=messages, tools=tool_defs,
                )
            except Exception as e:
                return AgentResult(
                    agent=self.name, content="",
                    tool_calls_made=total_tool_calls,
                    success=False, error=str(e),
                )

            text_blocks = []
            tool_uses = []

            for block in response.content:
                if block.type == "text":
                    text_blocks.append(block.text)
                elif block.type == "tool_use":
                    tool_uses.append(block)

            # If the model responded with only text (no tools), we're done.
            if not tool_uses:
                result = "\n".join(text_blocks)
                self.memory.add("assistant", result)
                self._last_result = AgentResult(
                    agent=self.name, content=result,
                    tool_calls_made=total_tool_calls,
                    tokens_used=response.usage.input_tokens + response.usage.output_tokens
                    if response.usage else 0,
                )
                return self._last_result

            # Record assistant turn (may include tool_use blocks)
            assistant_content: list[dict] = []
            for b in response.content:
                if b.type == "text":
                    assistant_content.append({"type": "text", "text": b.text})
                elif b.type == "tool_use":
                    assistant_content.append({
                        "type": "tool_use",
                        "id": b.id,
                        "name": b.name,
                        "input": b.input,
                    })
            messages.append({"role": "assistant", "content": assistant_content})

            # Execute each tool call
            tool_results: list[dict] = []
            for tu in tool_uses:
                total_tool_calls += 1
                result_text = self.tools.execute_tool(tu.name, dict(tu.input))
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": result_text,
                })

            messages.append({"role": "user", "content": tool_results})

        # Exhausted turns
        return AgentResult(
            agent=self.name,
            content="(Agent reached the maximum number of turns without a final answer.)",
            tool_calls_made=total_tool_calls,
            success=False,
            error="max_turns_exceeded",
        )

    # ── helpers ────────────────────────────────────────────────────

    @property
    def last_result(self) -> Optional[AgentResult]:
        return self._last_result
