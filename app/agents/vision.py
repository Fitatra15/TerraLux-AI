"""Vision specialist: reports ONNX model availability; refuses prediction when weights absent."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class VisionAgent(BaseAgent):
    name = "vision_agent"
    role = "ONNX leaf-vision model status gate"
    intents = ["vision"]
    allowed_tools = {"leaf_model_status"}

    def run(self, context: AgentContext) -> AgentResult:
        try:
            from app.leaf_diagnosis import get_model_status
            status = get_model_status()
        except Exception as exc:  # pragma: no cover - defensive
            return AgentResult(
                agent=self.name, intent=self.intents[0], status="UNAVAILABLE",
                summary="Vision status probe failed.", error=f"{type(exc).__name__}: {exc}",
                tools_used=["leaf_model_status"],
            )
        available = bool(status.get("backend")) and status.get("status") != "not_deployed"
        if not available:
            return AgentResult(
                agent=self.name,
                intent=self.intents[0],
                status="UNAVAILABLE",
                summary=(
                    "No validated ONNX leaf model manifest/weights configured; disease prediction "
                    "is refused rather than estimated. Configure LEAF_MODEL_PATH before diagnosis."
                ),
                payload={"model_status": status.get("status"), "available": False},
                tools_used=["leaf_model_status"],
            )
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status="REAL",
            summary=f"Vision model available ({status.get('status')}); predictions only on uploaded leaf photos.",
            payload={"model_status": status.get("status"), "available": True},
            tools_used=["leaf_model_status"],
        )
