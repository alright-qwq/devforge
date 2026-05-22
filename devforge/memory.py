"""Conversation memory — sliding window with smart summarization."""

from __future__ import annotations

from typing import Optional

from .db import Database


class Memory:
    """Manages short-term (in-memory) and long-term (DB) conversation history."""

    MAX_RECENT = 40  # keep at most this many recent messages in full

    def __init__(self, db: Database, agent_name: str) -> None:
        self.db = db
        self.agent_name = agent_name
        self._buffer: list[dict] = []

    def add(self, role: str, content: str) -> None:
        """Append a message to the buffer and persist it."""
        self._buffer.append({"role": role, "content": content})
        self.db.add_message(self.agent_name, role, content)

    def get_context_messages(self, limit: int = 30) -> list[dict]:
        """Return recent messages, trimming from the front if needed."""
        buf = list(self._buffer)
        if len(buf) > limit:
            buf = buf[-limit:]
        return buf

    def load_from_db(self, limit: int = 30) -> None:
        """Hydrate in-memory buffer from stored history."""
        rows = self.db.get_messages(self.agent_name, limit)
        self._buffer = [{"role": r["role"], "content": r["content"]} for r in rows]

    def clear(self) -> None:
        """Clear both in-memory buffer and persistent history for this agent."""
        self._buffer.clear()
        self.db.clear_messages(self.agent_name)

    def summarize_and_prune(self) -> Optional[str]:
        """If the buffer is too large, summarize older messages and replace them."""
        if len(self._buffer) <= self.MAX_RECENT:
            return None
        # Keep last 20, summarize the rest
        to_summarize = self._buffer[: -20]
        summary = self._build_summary(to_summarize)
        self._buffer = [{"role": "system", "content": f"[Prior context summary]\n{summary}"}] + self._buffer[-20:]
        return summary

    @staticmethod
    def _build_summary(messages: list[dict]) -> str:
        """Naive summary: concatenate first 200 chars of each message."""
        parts = []
        for m in messages[:15]:
            text = str(m.get("content", ""))[:200]
            if text.strip():
                parts.append(f"- [{m['role']}] {text}")
        return "\n".join(parts) if parts else "(empty history)"
