"""Mission 1.6 concrete specialist agents."""
from app.agents.base import BaseAgent, AgentContext, AgentResult
from app.agents.agronomy import AgronomyAgent
from app.agents.climate import ClimateAgent
from app.agents.market import MarketAgent
from app.agents.eo import EoAgent
from app.agents.rag import RagAgent
from app.agents.vision import VisionAgent

DEFAULT_AGENTS = [
    AgronomyAgent(),
    ClimateAgent(),
    MarketAgent(),
    EoAgent(),
    RagAgent(),
    VisionAgent(),
]

__all__ = [
    "BaseAgent",
    "AgentContext",
    "AgentResult",
    "AgronomyAgent",
    "ClimateAgent",
    "MarketAgent",
    "EoAgent",
    "RagAgent",
    "VisionAgent",
    "DEFAULT_AGENTS",
]
