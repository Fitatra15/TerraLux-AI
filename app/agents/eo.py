"""EO specialist: summarizes persisted REAL Sentinel-2 observations; never fabricates imagery."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class EoAgent(BaseAgent):
    name = "eo_agent"
    role = "Persistent satellite scalar indices and acquisition status"
    intents = ["eo"]
    allowed_tools = {"eo_observations"}

    def run(self, context: AgentContext) -> AgentResult:
        if context.parcel is None or context.db is None:
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="No parcel in scope for EO summary.", tools_used=[],
            )
        from app.models import EOObservation

        rows = (
            context.db.query(EOObservation)
            .filter(EOObservation.parcel_id == context.parcel.id)
            .order_by(EOObservation.acquired_at.desc())
            .limit(12)
            .all()
        )
        real = [r for r in rows if r.data_status == "REAL"]
        if not real:
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="No REAL Sentinel-2 acquisition persisted for this parcel yet.",
                payload={"observation_count": 0}, tools_used=["eo_observations"],
            )
        latest = real[0]
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status="REAL",
            summary=f"Latest REAL {latest.index_name} mean {latest.mean_val:.3f} from scene {latest.scene_id}.",
            payload={
                "observation_count": len(real),
                "latest_index": latest.index_name,
                "latest_mean": latest.mean_val,
                "latest_scene_id": latest.scene_id,
                "quality_status": latest.quality_status,
            },
            facts=[{
                "type": "observation",
                "scene_id": latest.scene_id,
                "index": latest.index_name,
                "mean": latest.mean_val,
            }],
            tools_used=["eo_observations"],
            provenance=[latest.provenance_json or {}],
        )
