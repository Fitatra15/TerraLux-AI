"""Mission 1.6 concrete specialist agents (plus Axis 3 science specialist)."""
from app.agents.base import BaseAgent, AgentContext, AgentResult
from app.agents.agronomy import AgronomyAgent
from app.agents.climate import ClimateAgent
from app.agents.market import MarketAgent
from app.agents.eo import EoAgent
from app.agents.rag import RagAgent
from app.agents.vision import VisionAgent
from app.agents.science import ScienceAgent

DEFAULT_AGENTS = [
    AgronomyAgent(),
    ClimateAgent(),
    MarketAgent(),
    EoAgent(),
    RagAgent(),
    VisionAgent(),
    ScienceAgent(),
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
    "ScienceAgent",
    "DEFAULT_AGENTS",
]
