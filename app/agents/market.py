"""Market specialist: live quote availability and ESTIMATED reference band separation."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class MarketAgent(BaseAgent):
    name = "market_agent"
    role = "Price quotes, FX and indicative margin context"
    intents = ["market"]
    allowed_tools = {"market_quote", "fx_rate"}

    def run(self, context: AgentContext) -> AgentResult:
        if context.parcel is None or context.db is None:
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="No parcel context; market quote unavailable.", tools_used=[],
            )
        from app.models import Recommendation, Plant
        from app.market_service import get_crop_price_quote, fetch_fx_rate

        top = (
            context.db.query(Recommendation)
            .filter(Recommendation.parcel_id == context.parcel.id)
            .order_by(Recommendation.score.desc())
            .first()
        )
        plant = top.plant if top else context.db.query(Plant).first()
        if plant is None:
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="No crop catalog available for pricing.", tools_used=[],
            )
        quote = get_crop_price_quote(plant, context.parcel.country or "MDG", include_estimate=True)
        fx = fetch_fx_rate("EUR", "MGA")
        summary = (
            f"{quote['crop_name']}: {quote['data_status']} price signal"
            + (f" at {quote['live_quote']['price']} {quote['live_quote']['currency']}/t."
               if quote.get("live_quote") else
               " (no live provider; ESTIMATED reference band only).")
        )
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status=quote["data_status"],
            summary=summary,
            payload={
                "crop_name": quote["crop_name"],
                "live_quote": quote.get("live_quote"),
                "estimate_band": quote.get("estimate_band"),
                "fx_eur_mga": {"rate": fx.get("rate"), "status": fx.get("data_status")},
            },
            tools_used=["market_quote", "fx_rate"],
            provenance=quote.get("provenance", []),
        )
