"""Climate specialist: observed GDD, water balance, anomaly and alert summary."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class ClimateAgent(BaseAgent):
    name = "climate_agent"
    role = "Observed-history climate indices and rule alerts"
    intents = ["climate"]
    allowed_tools = {"climate_indices", "climate_alerts"}

    def run(self, context: AgentContext) -> AgentResult:
        if context.parcel is None:
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="No parcel coordinates; climate indices unavailable.", tools_used=[],
            )
        from app import climate_service as cs

        series = cs.fetch_nasa_power_daily(context.parcel.latitude, context.parcel.longitude, days=365)
        if series["data_status"] != "REAL":
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="NASA POWER observed series unavailable; no climate assertion made.",
                error=series.get("error"), tools_used=[],
            )
        gdd = cs.gdd_series(series["daily"], cs.DEFAULT_BASE_TEMP_C)
        balance = cs.water_balance_series(series["daily"], context.parcel.latitude)
        alerts = cs.climate_alerts(series["daily"])
        summary = (
            f"Cumulative GDD {gdd['cumulative_gdd']} degree-days; "
            f"soil-water deficit {balance['cumulative_deficit_mm']} mm; "
            f"{len(alerts['alerts'])} rule alert(s)."
        )
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status="REAL",
            summary=summary,
            payload={
                "cumulative_gdd": gdd["cumulative_gdd"],
                "cumulative_deficit_mm": balance["cumulative_deficit_mm"],
                "final_storage_mm": balance["final_storage_mm"],
                "alert_count": len(alerts["alerts"]),
            },
            facts=[{"type": "alert", **a} for a in alerts["alerts"]],
            tools_used=["climate_indices", "climate_alerts"],
            provenance=[alerts.get("provenance", {})],
        )
