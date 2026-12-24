"""Mission 1.6 — Multi-agent orchestration primitives: typed messages, results and ACL.

Agents never write business records directly. Each agent declares the tools it may call;
the orchestrator enforces the ACL before dispatch. Every result carries a data-status label
(REAL / ESTIMATED / SIMULATED / UNAVAILABLE) and a provenance block.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger("terralux.agents.base")


@dataclass
class AgentContext:
    query: str
    user_id: str
    parcel_id: Optional[str] = None
    parcel: Optional[Any] = None
    db: Optional[Any] = None
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    agent: str
    intent: str
    status: str  # DataStatus.value
    summary: str
    payload: Dict[str, Any] = field(default_factory=dict)
    facts: List[Dict[str, Any]] = field(default_factory=list)
    tools_used: List[str] = field(default_factory=list)
    provenance: List[Dict[str, Any]] = field(default_factory=list)
    error: Optional[str] = None
    latency_ms: int = 0


class AgentACLError(PermissionError):
    pass


class BaseAgent:
    name: str = "base"
    role: str = "abstract agent"
    intents: List[str] = []
    allowed_tools: Set[str] = set()

    def can_handle(self, intent: str) -> bool:
        return intent in self.intents

    def check_tool(self, tool: str) -> None:
        if tool not in self.allowed_tools:
            raise AgentACLError(f"Tool '{tool}' is not permitted for agent '{self.name}'.")

    def run(self, context: AgentContext) -> AgentResult:  # pragma: no cover - abstract
        raise NotImplementedError

    def timed_run(self, context: AgentContext) -> AgentResult:
        started = time.perf_counter()
        try:
            result = self.run(context)
        except AgentACLError as exc:
            logger.warning("ACL denial in %s: %s", self.name, exc)
            result = AgentResult(
                agent=self.name,
                intent=context.extra.get("intent", ""),
                status="UNAVAILABLE",
                summary=f"Tool denied by ACL: {exc}",
                error=str(exc),
            )
        except Exception as exc:  # agents degrade individually; orchestrator continues
            logger.exception("Agent %s failed", self.name)
            result = AgentResult(
                agent=self.name,
                intent=context.extra.get("intent", ""),
                status="UNAVAILABLE",
                summary="Agent degraded; no assertion emitted.",
                error=f"{type(exc).__name__}: {exc}",
            )
        result.latency_ms = int((time.perf_counter() - started) * 1000)
        return result
