"""Mission 1.6 — Multi-agent orchestrator.

Responsibilities:
- Intent routing to specialist agents (agronomy, climate, market, EO, RAG, vision).
- Per-agent ACL enforcement through ``BaseAgent.allowed_tools``.
- Owner-scoped parcel resolution: a foreign or missing parcel yields no data, never a fallback.
- Typed provenance aggregation and an honest conclusion status:
  REAL > ESTIMATED > SIMULATED > UNAVAILABLE; a required unavailable specialist forces
  conclusion_status=UNAVAILABLE with an explicit refusal message.
- Structured trace persisted for audit (``agent_traces``).
"""
from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents import DEFAULT_AGENTS
from app.agents.base import AgentContext, AgentResult
from app.models import Parcel

logger = logging.getLogger("terralux.orchestrator")

INTENT_KEYWORDS: Dict[str, List[str]] = {
    "climate": ["gdd", "degree day", "water balance", "rainfall", "rain", "drought", "frost",
                "cyclone", "temperature", "weather", "humidity", "anomaly", "evapotranspiration"],
    "agronomy": ["crop", "recommend", "rotation", "soil", "planting", "variety", "which crop",
                 "suitability", "fertilizer", "legume", "cereal"],
    "market": ["price", "market", "margin", "fx", "currency", "ariary", "euro", "inflation",
               "cost", "revenue", "profit", "sale"],
    "eo": ["satellite", "ndvi", "vegetation", "sentinel", "observation", "remote sensing", "index"],
    "vision": ["leaf", "disease", "photo", "diagnosis", "pest", "fungus", "blight", "leaf photo"],
    "research": ["paper", "papers", "literature", "study", "studies", "citation", "doi",
                 "openalex", "crossref", "semantic scholar", "evidence", "publication",
                 "research", "abstract", "journal"],
}

AGENT_FOR_INTENT = {
    "agronomy": "agronomy_agent",
    "climate": "climate_agent",
    "market": "market_agent",
    "eo": "eo_agent",
    "vision": "vision_agent",
    "research": "science_agent",
}

_STATUS_RANK = {"UNAVAILABLE": 0, "SIMULATED": 1, "ESTIMATED": 2, "REAL": 3}


def classify_intents(query: str) -> List[str]:
    lowered = (query or "").lower()
    matched = [intent for intent, keywords in INTENT_KEYWORDS.items() if any(k in lowered for k in keywords)]
    # Stable order: most specific specialists first; RAG fills general questions.
    order = ["vision", "eo", "climate", "agronomy", "market", "research"]
    matched.sort(key=lambda i: order.index(i))
    return matched[:3]


def resolve_parcel(db: Session, user, parcel_id: Optional[str]):
    if parcel_id:
        return (
            db.query(Parcel)
            .filter(Parcel.id == parcel_id, Parcel.user_id == user.id)
            .first()
        )
    return (
        db.query(Parcel)
        .filter(Parcel.user_id == user.id)
        .order_by(Parcel.created_at.desc())
        .first()
    )


def _conclusion_status(results: List[AgentResult], required_unavailable: bool) -> str:
    statuses = [r.status for r in results]
    if required_unavailable and not any(s in ("REAL", "ESTIMATED") for s in statuses):
        return "UNAVAILABLE"
    usable = [s for s in statuses if s != "UNAVAILABLE"]
    if not usable:
        return "UNAVAILABLE"
    return max(usable, key=lambda s: _STATUS_RANK.get(s, 0))


def orchestrate(
    query: str,
    db: Session,
    user,
    *,
    parcel_id: Optional[str] = None,
    agents: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    specialists = {a.name: a for a in (agents or DEFAULT_AGENTS)}
    intents = classify_intents(query)
    parcel = resolve_parcel(db, user, parcel_id)

    selected_agents: List[Any] = []
    for intent in intents:
        agent_name = AGENT_FOR_INTENT.get(intent)
        if agent_name and agent_name in specialists:
            selected_agents.append(specialists[agent_name])
    if not selected_agents:
        selected_agents.append(specialists["rag_agent"])

    context = AgentContext(query=query, user_id=user.id, parcel_id=parcel.id if parcel else None,
                           parcel=parcel, db=db, extra={"intents": intents})

    results: List[AgentResult] = []
    for agent in selected_agents:
        context.extra["intent"] = agent.intents[0] if agent.intents else "general"
        results.append(agent.timed_run(context))

    # A vision-only request without a deployed model must not be dressed as an answer.
    vision_required = "vision" in intents
    vision_unavailable = any(r.agent == "vision_agent" and r.status == "UNAVAILABLE" for r in results)
    refused = vision_required and vision_unavailable and len(results) == 1

    conclusion = _conclusion_status(results, required_unavailable=vision_required and vision_unavailable)

    trace = [
        {
            "agent": r.agent,
            "intent": r.intent,
            "status": r.status,
            "tools_used": r.tools_used,
            "latency_ms": r.latency_ms,
            "summary": r.summary,
            "error": r.error,
        }
        for r in results
    ]
    provenance_chain: List[Dict[str, Any]] = []
    for r in results:
        provenance_chain.extend(r.provenance or [])

    answer_lines = [r.summary for r in results if r.summary]
    if refused:
        answer_lines.append(
            "Conclusion withheld: the requested specialist service is not deployed; configure the "
            "external model before relying on a diagnosis."
        )

    return {
        "query": query,
        "intents": intents,
        "parcel_id": parcel.id if parcel else None,
        "conclusion_status": conclusion,
        "refused": refused,
        "answer": "\n".join(f"• {line}" for line in answer_lines),
        "agents": [asdict(r) for r in results],
        "trace": trace,
        "provenance_chain": provenance_chain,
    }
