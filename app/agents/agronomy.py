"""Agronomy specialist: rules-v3 explainable recommendation components."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class AgronomyAgent(BaseAgent):
    name = "agronomy_agent"
    role = "Crop suitability and rotation advisory (rules-v3)"
    intents = ["agronomy_recommendation"]
    allowed_tools = {"rules_v3_recommendation", "rotation_planner"}

    def run(self, context: AgentContext) -> AgentResult:
        if context.parcel is None or context.db is None:
            return AgentResult(
                agent=self.name,
                intent=self.intents[0],
                status="UNAVAILABLE",
                summary="No owned parcel in scope; crop recommendation cannot be computed.",
                tools_used=[],
            )
        from app.agronomy_service import recommend_crops_v3, plan_rotation

        rec = recommend_crops_v3(context.parcel, context.db, limit=3)
        rotation = plan_rotation(context.parcel, context.db, seasons=2)
        top = rec["candidates"][0] if rec["candidates"] else None
        statuses = {c["status"] for c in (rec.get("component_status", {}) or {}).values()}
        agent_status = "REAL" if "REAL" in statuses and top else (
            "ESTIMATED" if top else "UNAVAILABLE"
        )
        summary = (
            f"Top advisory crop: {top['name']} (score {top['total_score']}/100, {rec['engine_version']})."
            if top
            else "No permitted crop scored for this parcel and country."
        )
        facts = [
            {
                "type": "candidate",
                "plant_id": c["plant_id"],
                "name": c["name"],
                "total_score": c["total_score"],
                "status": "ESTIMATED",
            }
            for c in rec["candidates"]
        ]
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status=agent_status,
            summary=summary,
            payload={
                "engine_version": rec["engine_version"],
                "component_status": rec["component_status"],
                "rotation_first_family": rotation["seasons"][0]["family"] if rotation["seasons"] else None,
            },
            facts=facts,
            tools_used=["rules_v3_recommendation", "rotation_planner"],
            provenance=rec.get("provenance", []),
        )
