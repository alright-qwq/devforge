"""Orchestrator — run multiple agents in sequence or parallel."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from .config import Config
from .llm import LLMClient
from .tools import AgentTools
from .db import Database
from .memory import Memory
from .agents.base import BaseAgent, AgentResult
from .agents.reviewer import ReviewerAgent
from .agents.planner import PlannerAgent
from .agents.docwriter import DocWriterAgent
from .agents.troubleshooter import TroubleshooterAgent


AGENT_REGISTRY = {
    "reviewer": ReviewerAgent,
    "planner": PlannerAgent,
    "docwriter": DocWriterAgent,
    "troubleshooter": TroubleshooterAgent,
}


class Orchestrator:
    """Creates, configures, and runs agents against a project."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.llm = LLMClient(config)
        self.tools = AgentTools(config.project_root)
        self.db = Database(config.devforge_dir / "devforge.db")

    def create_agent(self, name: str) -> BaseAgent:
        """Instantiate a named agent with shared LLM, tools, and memory."""
        cls = AGENT_REGISTRY.get(name)
        if cls is None:
            raise ValueError(f"Unknown agent: {name}. Available: {', '.join(AGENT_REGISTRY)}")
        memory = Memory(self.db, name)
        memory.load_from_db()
        return cls(self.llm, self.tools, memory)

    def run_agent(self, name: str, prompt: str) -> AgentResult:
        """Run a single agent and return its result."""
        agent = self.create_agent(name)
        return agent.run(prompt)

    def run_parallel(self, tasks: list[tuple[str, str]]) -> dict[str, AgentResult]:
        """Run multiple agents in parallel. Each task is (agent_name, prompt)."""
        results: dict[str, AgentResult] = {}

        def _run(agent_name: str, prompt: str) -> tuple[str, AgentResult]:
            return agent_name, self.run_agent(agent_name, prompt)

        with ThreadPoolExecutor(max_workers=min(len(tasks), 4)) as pool:
            futures = {pool.submit(_run, name, prompt): name for name, prompt in tasks}
            for future in as_completed(futures):
                name, result = future.result()
                results[name] = result

        return results

    def run_sequence(self, tasks: list[tuple[str, str]]) -> list[AgentResult]:
        """Run agents one after another, feeding context forward."""
        results: list[AgentResult] = []
        context = ""
        for name, prompt in tasks:
            full_prompt = prompt
            if context:
                full_prompt = f"{prompt}\n\n[Context from previous step]\n{context}"
            agent = self.create_agent(name)
            result = agent.run(full_prompt)
            results.append(result)
            if result.success:
                context = result.content[:2000]  # carry forward summary
        return results

    def close(self) -> None:
        self.db.close()
